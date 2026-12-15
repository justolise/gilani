"""
Resilient LLM Provider proxy.

Wraps any LLMProvider implementation with:
  - An independent in-process circuit breaker per provider
  - Bounded request timeouts
  - Fail-fast degraded behavior
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any

from api.ai.base import ChatMessage, LLMProvider, StreamChunk
from api.core.circuit_breaker import CircuitBreaker
from api.core.config import settings
from api.core.timeouts import with_timeout


class ResilientLLMProvider(LLMProvider):
    """Decorator around an LLMProvider enforcing timeouts and circuit breaking."""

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
        """Stream a complete provider response through breaker and timeout guards."""
        self._breaker.acquire_permission()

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
                except StopAsyncIteration:
                    break
                yield chunk

            # A chunk only proves that streaming started. Count success after the
            # provider generator completes normally, not after each partial delta.
            self._breaker.record_success()
        except asyncio.CancelledError:
            self._breaker.release_probe()
            raise
        except Exception as exc:
            if self._breaker.should_count_failure(exc):
                self._breaker.record_failure(exc)
            else:
                self._breaker.release_probe()
            raise
        finally:
            self._breaker.release_probe()
