"""
Unit tests for multi-provider resilient fallback chain (Gemini -> Groq -> Anthropic -> OpenAI).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import pytest

from api.ai.base import ChatMessage, LLMProvider, StreamChunk
from api.ai.providers.fallback import FallbackChainProvider
from api.core.errors import AppError, RateLimitError


class DummyFailingProvider(LLMProvider):
    def __init__(self, error: Exception) -> None:
        self._error = error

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
        raise self._error
        yield StreamChunk()  # pragma: no cover


class DummySuccessfulProvider(LLMProvider):
    def __init__(self, name: str) -> None:
        self._name = name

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
        yield StreamChunk(text=f"Hello from {self._name}", is_final=False)
        yield StreamChunk(text="", is_final=True)


@pytest.mark.asyncio
async def test_fallback_chain_first_success():
    p1 = DummySuccessfulProvider("gemini")
    p2 = DummySuccessfulProvider("groq")

    chain = FallbackChainProvider([("gemini", p1), ("groq", p2)])
    chunks = [c.text async for c in chain.stream([ChatMessage(role="user", content="Hi")])]
    assert "".join(chunks) == "Hello from gemini"


@pytest.mark.asyncio
async def test_fallback_chain_cascades_on_failure():
    # Gemini fails with 429 RateLimitError, Groq fails with 502, Anthropic succeeds
    p1 = DummyFailingProvider(RateLimitError("Gemini quota reached"))
    p2 = DummyFailingProvider(AppError("AI_ERROR", "Groq 502 Bad Gateway", status_code=502))
    p3 = DummySuccessfulProvider("anthropic")
    p4 = DummySuccessfulProvider("openai")

    chain = FallbackChainProvider(
        [
            ("gemini", p1),
            ("groq", p2),
            ("anthropic", p3),
            ("openai", p4),
        ]
    )

    chunks = [c.text async for c in chain.stream([ChatMessage(role="user", content="Hi")])]
    assert "".join(chunks) == "Hello from anthropic"


@pytest.mark.asyncio
async def test_fallback_chain_all_fail():
    p1 = DummyFailingProvider(RateLimitError("Gemini quota"))
    p2 = DummyFailingProvider(AppError("AI_ERROR", "Groq error", status_code=502))

    chain = FallbackChainProvider([("gemini", p1), ("groq", p2)])
    with pytest.raises(AppError):
        _ = [c async for c in chain.stream([ChatMessage(role="user", content="Hi")])]
