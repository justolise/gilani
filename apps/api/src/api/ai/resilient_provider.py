"""
Resilient LLM Provider proxy.

Wraps any LLMProvider implementation with:
  - Redis-shared circuit breaker state across API workers
  - Bounded request timeouts
  - Fail-fast degraded behavior
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any

from redis.asyncio import Redis

from api.ai.base import ChatMessage, LLMProvider, StreamChunk
from api.core.config import settings
from api.core.distributed_circuit_breaker import DistributedCircuitBreaker
from api.core.timeouts import with_timeout


class ResilientLLMProvider(LLMProvider):
    """Decorator around an LLMProvider enforcing timeouts and distributed circuit breaking."""

    def __init__(
        self,
        inner: LLMProvider,
        name: str,
        redis_client: Redis | None = None,
    ) -> None:
        self._inner = inner
        self._name = name
        self._breaker = DistributedCircuitBreaker(
            name=f"ai:{name}",
            redis_client=redis_client,
            failure_threshold=settings.ai_circuit_breaker_failures,
            recovery_timeout=settings.ai_circuit_breaker_recovery_seconds,
        )

    @property
    def provider_name(self) -> str:
        return self._name

    @property
    def resolved_model(self) -> str | None:
        return getattr(self._inner, "_resolved_model", None)

    async def stream(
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
        """Stream a complete provider response through breaker and timeout guards."""
        probe_token = await self._breaker.acquire_permission()

        try:
            stream_kwargs: dict[str, Any] = {
                "model": model,
                "system_prompt": system_prompt,
                "temperature": temperature,
                "max_steps": max_steps,
                "tools": tools,
                "response_schema": response_schema,
            }
            if max_output_tokens is not None:
                stream_kwargs["max_output_tokens"] = max_output_tokens
            stream_gen = self._inner.stream(messages, **stream_kwargs)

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

            # Count success only after the provider generator completes normally.
            await self._breaker.record_success(probe_token)
        except asyncio.CancelledError:
            await self._breaker.release_probe(probe_token)
            raise
        except Exception as exc:
            if self._breaker.should_count_failure(exc):
                await self._breaker.record_failure(exc, probe_token)
            else:
                await self._breaker.release_probe(probe_token)
            raise
        finally:
            await self._breaker.release_probe(probe_token)
