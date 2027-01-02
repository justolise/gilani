"""
Multi-Provider Resilient Fallback Chain.

Executes streaming generation through the configured provider order. When a
specific model is requested, its owning provider is tried first, followed by
the remaining configured providers in their normal fallback order.

Seamlessly fails over if an upstream provider fails, times out, or hits a rate limit,
ensuring uninterrupted streaming responses to students.
"""

from __future__ import annotations

import logging
import time
from collections.abc import AsyncIterator
from typing import Any

from api.ai.base import ChatMessage, LLMProvider, StreamChunk
from api.core.errors import AppError, RateLimitError

logger = logging.getLogger(__name__)


def _provider_for_model(model: str) -> str | None:
    """Return the provider family for a supported model identifier."""
    if model.startswith("gemini-"):
        return "gemini"
    if model.startswith("claude-"):
        return "anthropic"
    if model.startswith(("gpt-", "o1", "o3", "o4", "chatgpt-")):
        return "openai"
    if model.startswith(("llama-", "mixtral-", "gemma", "qwen/", "openai/")):
        return "groq"
    return None


class FallbackChainProvider(LLMProvider):
    """
    Iterates through a list of (name, provider) tuples.
    If the active provider encounters an error before yielding tokens,
    it automatically falls back to the next available provider in the chain.
    """

    def __init__(
        self,
        providers: list[tuple[str, LLMProvider]],
        *,
        allow_unlisted_model: bool = True,
        respect_order: bool = False,
        routing_policy_version: str | None = None,
        max_input_tokens: int | None = None,
        max_output_tokens: int | None = None,
        max_operation_cost_usd: Any | None = None,
        max_operation_credits: int | None = None,
        allow_fallback: bool = True,
    ) -> None:
        if not providers:
            raise ValueError("FallbackChainProvider requires at least one provider.")
        self._providers = providers
        self._allow_unlisted_model = allow_unlisted_model
        self._respect_order = respect_order
        self.routing_policy_version = routing_policy_version
        self.max_input_tokens = max_input_tokens
        self.max_output_tokens = max_output_tokens
        self.max_operation_cost_usd = max_operation_cost_usd
        self.max_operation_credits = max_operation_credits
        self.allow_fallback = allow_fallback
        self._active_provider_name: str | None = None
        self._active_provider: LLMProvider | None = None
        self._attempt_records: list[dict[str, Any]] = []

    @property
    def provider_name(self) -> str | None:
        return self._active_provider_name

    @property
    def resolved_model(self) -> str | None:
        return getattr(self._active_provider, "resolved_model", None)

    @property
    def attempt_records(self) -> list[dict[str, Any]]:
        return list(self._attempt_records)

    def get_provider_models(self, requested_model: str = "") -> list[tuple[str, str]]:
        """Return every provider/model that may be attempted for this request."""
        preferred = _provider_for_model(requested_model)
        return [
            (
                name,
                requested_model
                if name == preferred
                and (
                    self._allow_unlisted_model
                    or requested_model == getattr(provider, "resolved_model", None)
                )
                else str(getattr(provider, "resolved_model", "") or ""),
            )
            for name, provider in self._providers
        ]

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
        last_error: Exception | None = None
        self._attempt_records = []
        effective_max_output_tokens = max_output_tokens or self.max_output_tokens
        preferred = _provider_for_model(model)
        ordered_providers = self._providers
        if preferred and not self._respect_order:
            ordered_providers = sorted(
                self._providers,
                key=lambda item: item[0] != preferred,
            )

        for name, provider in ordered_providers:
            yielded_any = False
            saw_final_usage = False
            attempt_started_at = time.perf_counter()
            provider_model = (
                model
                if name == preferred
                and (
                    self._allow_unlisted_model or model == getattr(provider, "resolved_model", None)
                )
                else ""
            )
            attempt_record: dict[str, Any] = {
                "provider_key": name,
                "model_key": provider_model or getattr(provider, "resolved_model", None) or "",
                "raw_usage": None,
                "fallback_total_tokens": 0,
                "status": "interrupted",
                "latency_ms": None,
                "finish_reason": None,
                "error_code": None,
            }
            recorded = False
            try:
                self._active_provider_name = name
                self._active_provider = provider
                logger.info("Attempting AI generation with provider: %s", name)
                stream_kwargs: dict[str, Any] = {
                    "model": provider_model,
                    "system_prompt": system_prompt,
                    "temperature": temperature,
                    "max_steps": max_steps,
                    "tools": tools,
                    "response_schema": response_schema,
                }
                if effective_max_output_tokens is not None:
                    stream_kwargs["max_output_tokens"] = effective_max_output_tokens
                async for chunk in provider.stream(messages, **stream_kwargs):
                    yielded_any = True
                    if chunk.is_final:
                        attempt_record["raw_usage"] = dict(chunk.usage)
                        attempt_record["fallback_total_tokens"] = chunk.total_tokens
                        attempt_record["finish_reason"] = chunk.finish_reason or "stop"
                        saw_final_usage = True
                    yield chunk

                if not yielded_any:
                    last_error = RuntimeError(f"Provider {name} returned an empty stream.")
                    attempt_record["status"] = "failed"
                    attempt_record["error_code"] = "EMPTY_PROVIDER_STREAM"
                    logger.warning("%s", last_error)
                    continue

                attempt_record["status"] = "completed" if saw_final_usage else "partial"
                self._attempt_records.append(
                    {
                        **attempt_record,
                        "latency_ms": int((time.perf_counter() - attempt_started_at) * 1000),
                    }
                )
                recorded = True
                return
            except Exception as exc:
                last_error = exc
                attempt_record["status"] = "failed"
                raw_code = getattr(exc, "code", None)
                attempt_record["error_code"] = (
                    str(raw_code) if raw_code is not None else type(exc).__name__
                )
                logger.warning(
                    "Provider %s failed (yielded_any=%s): %s",
                    name,
                    yielded_any,
                    exc,
                )
                if yielded_any:
                    raise
            finally:
                if not recorded:
                    self._attempt_records.append(
                        {
                            **attempt_record,
                            "latency_ms": int((time.perf_counter() - attempt_started_at) * 1000),
                        }
                    )
        logger.error("All providers in fallback chain failed. Last error: %s", last_error)
        if isinstance(last_error, (RateLimitError, AppError)):
            raise last_error
        raise AppError(
            code="AI_ALL_PROVIDERS_FAILED",
            message="All AI providers are currently unavailable. Please try again shortly.",
            status_code=503,
        ) from last_error
