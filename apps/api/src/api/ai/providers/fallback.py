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

    def __init__(self, providers: list[tuple[str, LLMProvider]]) -> None:
        if not providers:
            raise ValueError("FallbackChainProvider requires at least one provider.")
        self._providers = providers
        self._active_provider_name: str | None = None
        self._active_provider: LLMProvider | None = None

    @property
    def provider_name(self) -> str | None:
        return self._active_provider_name

    @property
    def resolved_model(self) -> str | None:
        return getattr(self._active_provider, "resolved_model", None)

    async def stream(
        self,
        messages: list[ChatMessage],
        *,
        model: str = "",
        system_prompt: str = "",
        temperature: float = 0.2,
        max_steps: int = 10,
        tools: dict[str, Any] | None = None,
        response_schema: type[Any] | None = None,
    ) -> AsyncIterator[StreamChunk]:
        last_error: Exception | None = None
        preferred = _provider_for_model(model)
        ordered_providers = self._providers
        if preferred:
            ordered_providers = sorted(
                self._providers,
                key=lambda item: item[0] != preferred,
            )

        for name, provider in ordered_providers:
            yielded_any = False
            try:
                self._active_provider_name = name
                self._active_provider = provider
                logger.info("Attempting AI generation with provider: %s", name)
                provider_model = model if name == preferred else ""
                async for chunk in provider.stream(
                    messages,
                    model=provider_model,
                    system_prompt=system_prompt,
                    temperature=temperature,
                    max_steps=max_steps,
                    tools=tools,
                    response_schema=response_schema,
                ):
                    yielded_any = True
                    yield chunk
                # Some providers can return HTTP 200 with an empty body. Treat that
                # as a transient provider failure and try the next configured provider.
                if not yielded_any:
                    last_error = RuntimeError(f"Provider {name} returned an empty stream.")
                    logger.warning("%s", last_error)
                    continue

                # If we completed the stream successfully, stop fallback loop
                return
            except Exception as exc:
                last_error = exc
                logger.warning(
                    "Provider %s failed (yielded_any=%s): %s",
                    name,
                    yielded_any,
                    exc,
                )
                # If tokens were already sent over SSE, fail rather than corrupt stream
                if yielded_any:
                    raise

                # Continue to next provider in fallback chain
                continue

        logger.error("All providers in fallback chain failed. Last error: %s", last_error)
        if isinstance(last_error, (RateLimitError, AppError)):
            raise last_error
        raise AppError(
            code="AI_ALL_PROVIDERS_FAILED",
            message="All AI providers are currently unavailable. Please try again shortly.",
            status_code=503,
        ) from last_error
