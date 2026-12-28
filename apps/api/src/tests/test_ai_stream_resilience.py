from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import pytest

from api.ai.base import ChatMessage, LLMProvider, StreamChunk
from api.ai.resilient_provider import ResilientLLMProvider
from api.core.circuit_breaker import CircuitBreaker, CircuitBreakerOpenError, CircuitState
from api.core.config import settings
from api.core.errors import BadRequestError, RateLimitError


class ChunkThenFailProvider(LLMProvider):
    def __init__(self, error: Exception) -> None:
        self.error = error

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
        yield StreamChunk(text="partial", is_final=False)
        raise self.error


class ImmediateFailureProvider(LLMProvider):
    def __init__(self, error: Exception) -> None:
        self.error = error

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
        raise self.error
        yield StreamChunk()  # pragma: no cover


@pytest.mark.asyncio
async def test_partial_chunks_do_not_reset_consecutive_stream_failures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "ai_circuit_breaker_failures", 2)
    provider = ResilientLLMProvider(
        ChunkThenFailProvider(RuntimeError("upstream disconnected")),
        "stream-resilience-partial",
    )

    for _ in range(2):
        stream = provider.stream([ChatMessage(role="user", content="Hi")], model="test")
        assert (await anext(stream)).text == "partial"
        with pytest.raises(RuntimeError, match="upstream disconnected"):
            await anext(stream)

    assert provider._breaker.state == CircuitState.OPEN


@pytest.mark.asyncio
async def test_provider_rate_limit_counts_but_client_validation_does_not(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "ai_circuit_breaker_failures", 1)
    rate_limited = ResilientLLMProvider(
        ImmediateFailureProvider(RateLimitError("Gemini quota exceeded")),
        "stream-resilience-rate-limited",
    )
    with pytest.raises(RateLimitError):
        _ = [chunk async for chunk in rate_limited.stream([], model="test")]
    assert rate_limited._breaker.state == CircuitState.OPEN

    invalid_request = ResilientLLMProvider(
        ImmediateFailureProvider(BadRequestError("Invalid request")),
        "stream-resilience-invalid-request",
    )
    with pytest.raises(BadRequestError):
        _ = [chunk async for chunk in invalid_request.stream([], model="test")]
    assert invalid_request._breaker.state == CircuitState.CLOSED


def test_half_open_allows_only_one_probe_at_a_time() -> None:
    breaker = CircuitBreaker("test", failure_threshold=1, recovery_timeout=0)
    breaker.record_failure(RuntimeError("upstream failed"))

    breaker.acquire_permission()
    assert breaker.state == CircuitState.HALF_OPEN
    with pytest.raises(CircuitBreakerOpenError):
        breaker.acquire_permission()

    breaker.release_probe()
    breaker.acquire_permission()
    breaker.record_success()
    assert breaker.state == CircuitState.CLOSED
