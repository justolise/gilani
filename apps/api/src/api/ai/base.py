"""
Provider-neutral LLM streaming protocol.

The application never imports a concrete LLM SDK.  Adapters live in
`api/ai/providers/` and are selected via the LLM_PROVIDER env variable.
Adding a new provider = implementing LLMProvider + StreamChunk iteration,
registering in `get_llm_provider()`, and setting the env var — zero
application code changes required.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable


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

    text      — partial assistant text delta (may be empty during tool steps)
    is_final  — True on the last chunk; subsequent fields are populated
    finish_reason — "stop" | "max_tokens" | "tool_calls" | "error" | None
    total_tokens  — cumulative token count (populated on final chunk)
    usage         — raw provider usage dict (populated on final chunk)
    """

    text: str = ""
    is_final: bool = False
    finish_reason: str | None = None
    total_tokens: int = 0
    usage: dict[str, Any] = field(default_factory=dict)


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
        tools: dict[str, Any] | None = None,
        response_schema: type[Any] | None = None,
    ) -> AsyncIterator[StreamChunk]:
        """Yield StreamChunk objects until is_final=True."""
        ...  # pragma: no cover
