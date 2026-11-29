"""
Google Gemini LLM adapter.

Uses the official `google-genai` SDK behind the LLMProvider protocol.
All credentials and model defaults come from environment variables only.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from api.ai.base import ChatMessage, LLMProvider, StreamChunk
from api.core.errors import RateLimitError


class _GeminiRateLimitError(RateLimitError):
    """Raised when Gemini returns a 429 quota error."""

    pass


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
        try:
            import google.genai as genai  # type: ignore[import-untyped]
            from google.genai import types as gtypes  # type: ignore[import-untyped]
        except ImportError as exc:
            raise ImportError(
                "Install google-genai to use GeminiProvider: uv add google-genai"
            ) from exc

        client = genai.Client(api_key=self._api_key)
        resolved_model = model or self._default_model

        # Build Gemini content list
        contents: list[gtypes.Content] = []
        for msg in messages:
            role = "user" if msg.role != "assistant" else "model"
            contents.append(gtypes.Content(role=role, parts=[gtypes.Part(text=msg.content)]))

        config = gtypes.GenerateContentConfig(
            temperature=temperature,
            system_instruction=system_prompt if system_prompt else None,
            response_mime_type="application/json" if response_schema is not None else None,
            response_schema=response_schema,
        )

        full_text = ""
        try:
            # pyrefly: ignore[not-iterable]
            stream_resp = await client.aio.models.generate_content_stream(
                model=resolved_model,
                contents=contents,
                config=config,
            )
            async for chunk in stream_resp:
                delta = chunk.text or ""
                full_text += delta
                usage_meta = getattr(chunk, "usage_metadata", None)
                total = getattr(usage_meta, "total_token_count", 0) or 0
                yield StreamChunk(
                    text=delta,
                    is_final=False,
                    total_tokens=total,
                )
        except Exception as exc:
            msg = str(exc)
            if "429" in msg or "quota" in msg.lower() or "rate" in msg.lower():
                raise _GeminiRateLimitError(
                    "Gemini quota exceeded. Please try again shortly."
                ) from exc
            raise

        yield StreamChunk(text="", is_final=True, finish_reason="stop")
