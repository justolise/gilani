"""
OpenAI LLM streaming adapter.

Communicates with OpenAI v1 Chat Completions API using HTTPX streaming.
Zero heavy SDK dependencies; 100% async streaming compliant with LLMProvider.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from api.ai.base import ChatMessage, LLMProvider, StreamChunk
from api.ai.providers._openai_compat import stream_openai_compatible


class OpenAIProvider(LLMProvider):
    """
    OpenAI streaming provider adapter.

    Supports GPT-4o, GPT-4o-mini, o1, etc.
    """

    def __init__(self, api_key: str, default_model: str = "gpt-4o-mini") -> None:
        if not api_key:
            raise ValueError("OPENAI_API_KEY must not be empty.")
        self._api_key = api_key
        self._default_model = default_model
        self._resolved_model = default_model
        self._endpoint = "https://api.openai.com/v1/chat/completions"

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
        resolved_model = (
            model
            if model.startswith(("gpt-", "o1", "o3", "o4", "chatgpt-"))
            else self._default_model
        )
        self._resolved_model = resolved_model
        async for chunk in stream_openai_compatible(
            provider_name="OpenAI",
            endpoint=self._endpoint,
            api_key=self._api_key,
            model=resolved_model,
            messages=messages,
            system_prompt=system_prompt,
            temperature=temperature,
            max_steps=max_steps,
            max_output_tokens=max_output_tokens,
            tools=tools,
            response_schema=response_schema,
        ):
            yield chunk
