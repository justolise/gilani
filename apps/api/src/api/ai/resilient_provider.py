"""
Resilient LLM Provider proxy.

Wraps any LLMProvider implementation with:
  - An independent Circuit Breaker per provider
  - Bounded request timeouts
  - Fail-fast degraded behavior
"""

from __future__ import annotations

import time
from collections.abc import AsyncIterator
from typing import Any

from api.ai.base import ChatMessage, LLMProvider, StreamChunk
from api.core.circuit_breaker import CircuitBreaker, CircuitBreakerOpenError, CircuitState
from api.core.config import settings
from api.core.timeouts import with_timeout


class ResilientLLMProvider(LLMProvider):
    """
    Decorator around an LLMProvider enforcing timeouts and circuit breaking.
    """

    def __init__(self, inner: LLMProvider, name: str) -> None:
        self._inner = inner
        self._name = name
        self._breaker = CircuitBreaker(
            name=f"ai:{name}",
            failure_threshold=settings.ai_circuit_breaker_failures,
            recovery_timeout=settings.ai_circuit_breaker_recovery_seconds,
        )

    async def stream(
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
        """Stream response through circuit breaker and timeout guards."""
        # Check breaker state before opening stream
        if self._breaker.state == CircuitState.OPEN:
            elapsed = time.monotonic() - self._breaker._last_state_change
            remaining = max(0.0, self._breaker.recovery_timeout - elapsed)
            raise CircuitBreakerOpenError(self._breaker.name, remaining)

        try:
            stream_gen = self._inner.stream(
                messages,
                model=model,
                system_prompt=system_prompt,
                temperature=temperature,
                max_steps=max_steps,
                tools=tools,
                response_schema=response_schema,
            )

            async def _next_chunk(iterator: AsyncIterator[StreamChunk]) -> StreamChunk:
                return await anext(iterator)

            while True:
                try:
                    chunk = await with_timeout(
                        _next_chunk(stream_gen),
                        timeout_seconds=settings.ai_request_timeout_seconds,
                        dependency_name=f"AI Provider ({self._name})",
                    )
                    self._breaker.record_success()
                    yield chunk
                except StopAsyncIteration:
                    break
        except Exception as exc:
            self._breaker.record_failure(exc)
            raise
