"""
Multi-Provider Resilient Fallback Chain.

Executes streaming generation through a prioritized provider order:
  1. Google Gemini (primary)
  2. Groq (ultra-low latency LLaMA-3.3-70b fallback)
  3. Anthropic (high-reasoning Claude 3.5 Sonnet fallback)
  4. OpenAI (resilient GPT-4o-mini anchor)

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

        for name, provider in self._providers:
            yielded_any = False
            try:
                logger.info("Attempting AI generation with provider: %s", name)
                async for chunk in provider.stream(
                    messages,
                    model=model if name == "gemini" else "",  # pass model or use provider default
                    system_prompt=system_prompt,
                    temperature=temperature,
                    max_steps=max_steps,
                    tools=tools,
                    response_schema=response_schema,
                ):
                    yielded_any = True
                    yield chunk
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
