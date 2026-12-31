"""
Google Gemini LLM adapter.

Uses the official `google-genai` SDK behind the LLMProvider protocol.
All credentials and model defaults come from environment variables only.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from api.ai.base import (
    ChatMessage,
    LLMProvider,
    StreamChunk,
    build_tool_call_records,
    execute_tool_calls,
    resolve_tool_spec,
    validate_inline_attachment_mime,
)
from api.core.errors import AppError, RateLimitError


def _encode_gemini_attachment_parts(message_parts: list[dict[str, Any]], gtypes: Any) -> list[Any]:
    """Convert validated inline attachments into Gemini SDK parts."""
    encoded: list[Any] = []
    for part in message_parts:
        if part.get("type") != "inline_data":
            continue
        mime = validate_inline_attachment_mime(part.get("mime_type"))
        raw_data = part.get("data")
        if not isinstance(raw_data, (bytes, bytearray)):
            raise AppError(
                code="INVALID_ATTACHMENT_DATA",
                message="The attached file data is invalid. Please upload it again.",
                status_code=422,
            )
        encoded.append(gtypes.Part.from_bytes(data=bytes(raw_data), mime_type=mime))
    return encoded


class _GeminiRateLimitError(RateLimitError):
    """Raised when Gemini returns an upstream quota or rate-limit error."""


def _extract_candidate_parts(
    chunk: Any,
    step: int,
    pending_call_count: int,
) -> tuple[str, list[Any], list[tuple[str, str, dict[str, Any]]], str | None]:
    """Read text and tool calls from response parts without using chunk.text.

    The SDK's chunk.text convenience accessor warns when a response contains
    function-call parts. Reading each Part directly avoids that warning and
    preserves the complete model turn for the next tool round-trip.
    """
    text_deltas: list[str] = []
    model_parts: list[Any] = []
    pending_calls: list[tuple[str, str, dict[str, Any]]] = []
    finish_reason: str | None = None

    candidates = getattr(chunk, "candidates", None) or []
    if not candidates:
        return "", model_parts, pending_calls, finish_reason

    candidate = candidates[0]
    raw_finish_reason = getattr(candidate, "finish_reason", None)
    if raw_finish_reason is not None:
        finish_reason = str(getattr(raw_finish_reason, "value", raw_finish_reason)).lower()

    content = getattr(candidate, "content", None)
    raw_parts = getattr(content, "parts", None) or []
    for part in raw_parts:
        # Keep every part, in order, for the model's tool-call continuation.
        model_parts.append(part)

        part_text = getattr(part, "text", None)
        if part_text and not getattr(part, "thought", False):
            text_deltas.append(part_text)

        function_call = getattr(part, "function_call", None)
        if function_call is not None:
            call_id = (
                getattr(function_call, "id", None)
                or f"call_{step}_{pending_call_count + len(pending_calls) + 1}"
            )
            call_args = dict(getattr(function_call, "args", None) or {})
            pending_calls.append((call_id, getattr(function_call, "name", None) or "", call_args))

    return "".join(text_deltas), model_parts, pending_calls, finish_reason


class GeminiProvider(LLMProvider):
    """
    Google Gemini streaming adapter (google-genai SDK).

    Required env vars (read from settings at construction time):
      GEMINI_API_KEY   — API key
      GEMINI_MODEL     — e.g. "gemini-2.5-flash" (default)
    """

    def __init__(self, api_key: str, default_model: str) -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY must not be empty.")
        self._api_key = api_key
        self._default_model = default_model
        self._resolved_model = default_model

    async def stream(
        self,
        messages: list[ChatMessage],
        *,
        model: str = "",
        system_prompt: str = "",
        temperature: float = 0.2,
        max_steps: int = 10,
        max_output_tokens: int | None = None,
        tools: dict[str, Any] | None = None,
        response_schema: type[Any] | None = None,
    ) -> AsyncIterator[StreamChunk]:
        try:
            import google.genai as genai  # type: ignore[import-untyped]
            from google.genai import types as gtypes  # type: ignore[import-untyped]
        except ImportError as exc:
            raise ImportError(
                "Install google-genai to use GeminiProvider: uv add google-genai"
            ) from exc

        client = genai.Client(api_key=self._api_key)
        resolved_model = model if model.startswith("gemini-") else self._default_model
        self._resolved_model = resolved_model

        # Build Gemini content list
        contents: list[gtypes.Content] = []
        for msg in messages:
            role = "user" if msg.role != "assistant" else "model"
            parts: list[gtypes.Part] = []
            parts.extend(_encode_gemini_attachment_parts(msg.parts, gtypes))
            parts.append(gtypes.Part(text=msg.content))
            contents.append(gtypes.Content(role=role, parts=parts))

        gemini_tools: list[gtypes.Tool] | None = None
        if tools and response_schema is None:
            declarations = [
                gtypes.FunctionDeclaration(
                    name=spec.name,
                    description=spec.description,
                    parameters_json_schema=spec.parameters,
                )
                for name, raw in tools.items()
                for spec in [resolve_tool_spec(name, raw)]
            ]
            if declarations:
                gemini_tools = [gtypes.Tool(function_declarations=declarations)]

        # Keep this shared system instruction stable and separate from user context.
        # Gemini 2.5 applies implicit context caching to repeated prompt prefixes;
        # do not add per-user data, timestamps, or request IDs to this instruction.
        config_kwargs: dict[str, Any] = {
            "temperature": temperature,
            "max_output_tokens": max_output_tokens or 8192,
            "system_instruction": system_prompt if system_prompt else None,
            "response_mime_type": "application/json" if response_schema is not None else None,
            "response_schema": response_schema,
        }
        if gemini_tools is not None:
            config_kwargs["tools"] = gemini_tools
            config_kwargs["automatic_function_calling"] = gtypes.AutomaticFunctionCallingConfig(
                disable=True
            )
        config = gtypes.GenerateContentConfig(**config_kwargs)

        steps_limit = max(1, max_steps)
        cumulative_tokens = 0
        cumulative_usage: dict[str, int] = {}
        final_step = 1
        last_finish_reason = "stop"

        try:
            for step in range(1, steps_limit + 1):
                final_step = step
                step_tokens = 0
                step_usage: dict[str, int] = {}
                step_finish_reason = "stop"
                model_parts: list[gtypes.Part] = []
                pending_calls: list[tuple[str, str, dict[str, Any]]] = []

                # pyrefly: ignore[not-iterable]
                stream_resp = await client.aio.models.generate_content_stream(
                    model=resolved_model,
                    contents=contents,
                    config=config,
                )
                async for chunk in stream_resp:
                    delta, chunk_parts, chunk_calls, finish_reason = _extract_candidate_parts(
                        chunk,
                        step,
                        len(pending_calls),
                    )
                    model_parts.extend(chunk_parts)
                    pending_calls.extend(chunk_calls)

                    usage_meta = getattr(chunk, "usage_metadata", None)
                    chunk_tokens = getattr(usage_meta, "total_token_count", 0) or 0
                    if chunk_tokens:
                        step_tokens = chunk_tokens
                    if usage_meta is not None:
                        for usage_field in (
                            "prompt_token_count",
                            "cached_content_token_count",
                            "candidates_token_count",
                            "thoughts_token_count",
                            "total_token_count",
                        ):
                            usage_value = getattr(usage_meta, usage_field, None)
                            if usage_value is not None:
                                step_usage[usage_field] = int(usage_value)

                    if finish_reason is not None and (
                        "max_tokens" in finish_reason or "length" in finish_reason
                    ):
                        step_finish_reason = "max_tokens"

                    if delta:
                        yield StreamChunk(
                            text=delta,
                            is_final=False,
                            total_tokens=cumulative_tokens + step_tokens,
                            step=step,
                        )

                cumulative_tokens += step_tokens
                for usage_field, usage_value in step_usage.items():
                    cumulative_usage[usage_field] = (
                        cumulative_usage.get(usage_field, 0) + usage_value
                    )

                if pending_calls and tools and step < steps_limit:
                    call_records = build_tool_call_records(pending_calls)
                    yield StreamChunk(
                        text="",
                        is_final=False,
                        finish_reason="tool_calls",
                        total_tokens=cumulative_tokens,
                        step=step,
                        tool_calls=call_records,
                    )
                    _, result_records = await execute_tool_calls(tools, pending_calls)
                    yield StreamChunk(
                        text="",
                        is_final=False,
                        finish_reason="tool_calls",
                        total_tokens=cumulative_tokens,
                        step=step,
                        tool_results=result_records,
                    )
                    contents.append(gtypes.Content(role="model", parts=model_parts))
                    response_parts = [
                        gtypes.Part.from_function_response(
                            name=res["toolName"],
                            response=res["result"],
                        )
                        for res in result_records
                    ]
                    contents.append(gtypes.Content(role="user", parts=response_parts))
                    continue

                last_finish_reason = "tool_calls" if pending_calls else step_finish_reason
                break
        except Exception as exc:
            msg = str(exc)
            if (
                "429" in msg
                or "503" in msg
                or "unavailable" in msg.lower()
                or "quota" in msg.lower()
                or "rate" in msg.lower()
            ):
                raise _GeminiRateLimitError(
                    "Gemini is temporarily busy or quota exceeded. Please try again shortly."
                ) from exc
            raise

        yield StreamChunk(
            text="",
            is_final=True,
            finish_reason=last_finish_reason,
            total_tokens=cumulative_tokens,
            usage=cumulative_usage,
            step=final_step,
        )
