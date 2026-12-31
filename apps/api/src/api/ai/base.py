"""
Provider-neutral LLM streaming protocol.

The application never imports a concrete LLM SDK.  Adapters live in
`api/ai/providers/` and are selected via the LLM_PROVIDER env variable.
Adding a new provider = implementing LLMProvider + StreamChunk iteration,
registering in `get_llm_provider()`, and setting the env var — zero
application code changes required.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
from abc import abstractmethod
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol, cast, runtime_checkable

from api.core.errors import AppError


@dataclass(frozen=True, slots=True)
class ToolDefinition:
    """Provider-neutral callable tool specification for multi-step LLM runs."""

    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[..., Awaitable[Any] | Any]


def resolve_tool_spec(name: str, raw: Any) -> ToolDefinition:
    """Normalize a ToolDefinition, dict spec, or callable into ToolDefinition."""
    if isinstance(raw, ToolDefinition):
        return raw
    if isinstance(raw, dict):
        return ToolDefinition(
            name=str(raw.get("name") or name),
            description=str(raw.get("description") or ""),
            parameters=dict(raw.get("parameters") or {"type": "object", "properties": {}}),
            handler=raw["handler"],
        )
    if callable(raw):
        return ToolDefinition(
            name=name,
            description=(inspect.getdoc(raw) or name).splitlines()[0],
            parameters={"type": "object", "properties": {}},
            handler=raw,
        )
    raise TypeError(f"Unsupported tool definition for {name!r}: {type(raw).__name__}")


def build_tool_call_records(
    calls: list[tuple[str, str, dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Build SSE-ready tool_call records prior to executing tools."""
    return [
        {"toolCallId": call_id, "toolName": tool_name, "args": args}
        for call_id, tool_name, args in calls
    ]


async def execute_tool_calls(
    tools: dict[str, Any],
    calls: list[tuple[str, str, dict[str, Any]]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """
    Execute a batch of provider tool calls concurrently.

    Args:
        tools: Tool registry keyed by tool name.
        calls: List of (tool_call_id, tool_name, arguments_dict).

    Returns:
        (tool_call_records, tool_result_records)
    """
    normalized = {name: resolve_tool_spec(name, spec) for name, spec in tools.items()}

    async def _run_one(call_id: str, tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
        spec = normalized.get(tool_name)
        if spec is None:
            return {
                "toolCallId": call_id,
                "toolName": tool_name,
                "result": {"error": f"Unknown tool: {tool_name}"},
            }
        try:
            res = spec.handler(**args)
            if inspect.isawaitable(res):
                res = await res
            payload = res if isinstance(res, dict) else {"output": res}
        except Exception as exc:
            logging.getLogger(__name__).warning("Tool %s failed: %s", tool_name, exc)
            payload = {
                "error": "Tool temporarily unavailable.",
                "instruction": (
                    "This verification tool failed or is unavailable right now. "
                    "Do NOT guess, invent, or fabricate facts, numbers, or URLs. "
                    "Transparently inform the student that this lookup was unavailable "
                    "and share only what you are 100% certain of."
                ),
            }
        return {"toolCallId": call_id, "toolName": tool_name, "result": payload}

    call_records = [
        {"toolCallId": cid, "toolName": name, "args": args} for cid, name, args in calls
    ]
    result_records = list(
        await asyncio.gather(*(_run_one(cid, name, args) for cid, name, args in calls))
    )
    return call_records, result_records


@dataclass(frozen=True, slots=True)
class ChatMessage:
    """Portable chat message representation (OpenAI-compatible roles)."""

    role: str  # "user" | "assistant" | "system" | "tool"
    content: str
    parts: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class StreamChunk:
    """
    A single incremental chunk from an LLM stream.

    text         — partial assistant text delta (may be empty during tool steps)
    is_final     — True on the last chunk; subsequent fields are populated
    finish_reason — "stop" | "max_tokens" | "tool_calls" | "error" | None
    total_tokens — cumulative token count (populated on final chunk)
    usage        — raw provider usage dict (populated on final chunk)
    step         — 1-based generation step index when emitted during multi-step runs
    tool_calls   — normalized tool invocations executed on this step
    tool_results — normalized tool outputs produced on this step
    """

    text: str = ""
    is_final: bool = False
    finish_reason: str | None = None
    total_tokens: int = 0
    usage: dict[str, Any] = field(default_factory=dict)
    step: int | None = None
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    tool_results: list[dict[str, Any]] = field(default_factory=list)


def get_provider_models(
    provider: LLMProvider,
    requested_model: str,
    fallback_provider: str,
) -> list[tuple[str, str]]:
    """Return every provider/model that may execute this request."""
    getter = getattr(provider, "get_provider_models", None)
    if callable(getter):
        typed_getter = cast(Callable[[str], list[tuple[str, str]]], getter)
        models = typed_getter(requested_model)
        if models:
            return models

    resolved_model = getattr(provider, "resolved_model", None)
    model_key = requested_model
    if isinstance(resolved_model, str) and resolved_model:
        model_key = resolved_model
    return [(fallback_provider, model_key)]


@runtime_checkable
class LLMProvider(Protocol):
    """Port for any LLM streaming backend."""

    @abstractmethod
    def stream(
        self,
        messages: list[ChatMessage],
        *,
        model: str,
        system_prompt: str = "",
        temperature: float = 0.2,
        max_steps: int = 10,
        max_output_tokens: int | None = None,
        tools: dict[str, Any] | None = None,
        response_schema: type[Any] | None = None,
    ) -> AsyncIterator[StreamChunk]:
        """Yield StreamChunk objects until is_final=True."""
        ...  # pragma: no cover


SUPPORTED_INLINE_ATTACHMENT_MIME_TYPES = frozenset(
    {
        "image/jpeg",
        "image/png",
        "image/webp",
        "image/gif",
        "application/pdf",
    }
)


def validate_inline_attachment_mime(mime_type: object) -> str:
    """Reject inline attachment types that provider adapters do not implement."""
    mime = mime_type.strip().lower() if isinstance(mime_type, str) else ""
    if mime not in SUPPORTED_INLINE_ATTACHMENT_MIME_TYPES:
        raise AppError(
            code="UNSUPPORTED_ATTACHMENT_TYPE",
            message=(
                "This AI provider cannot process the attached file type. "
                "Upload a supported image or PDF, or convert the file to text."
            ),
            status_code=422,
        )
    return mime
