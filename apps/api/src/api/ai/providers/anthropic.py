"""
Anthropic Claude LLM streaming adapter.

Communicates with Anthropic Messages API v1 using HTTPX streaming.
Zero heavy SDK dependencies; 100% async streaming compliant with LLMProvider.
"""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from typing import Any

import httpx

from api.ai.base import ChatMessage, LLMProvider, StreamChunk
from api.core.errors import AppError, RateLimitError

logger = logging.getLogger(__name__)


class AnthropicProvider(LLMProvider):
    """
    Anthropic Claude streaming provider adapter.

    High-reasoning provider supporting Claude 3.5 Sonnet, Claude 3 Opus, etc.
    """

    def __init__(self, api_key: str, default_model: str = "claude-3-5-sonnet-20241022") -> None:
        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY must not be empty.")
        self._api_key = api_key
        self._default_model = default_model
        self._endpoint = "https://api.anthropic.com/v1/messages"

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
        resolved_model = model or self._default_model

        formatted_messages: list[dict[str, str]] = []
        for msg in messages:
            role = "user" if msg.role != "assistant" else "assistant"
            formatted_messages.append({"role": role, "content": msg.content})

        headers = {
            "x-api-key": self._api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        body: dict[str, Any] = {
            "model": resolved_model,
            "messages": formatted_messages,
            "max_tokens": 4096,
            "temperature": temperature,
            "stream": True,
        }
        if system_prompt:
            body["system"] = system_prompt

        async with httpx.AsyncClient(timeout=90.0) as client:
            try:
                async with client.stream(
                    "POST", self._endpoint, headers=headers, json=body
                ) as resp:
                    if resp.status_code == 429:
                        raise RateLimitError("Anthropic rate limit exceeded.")
                    if resp.status_code >= 400:
                        err_text = await resp.aread()
                        logger.error(
                            "Anthropic error %d: %s",
                            resp.status_code,
                            err_text.decode("utf-8", errors="ignore"),
                        )
                        raise AppError(
                            code="AI_PROVIDER_ERROR",
                            message=f"Anthropic returned {resp.status_code}",
                            status_code=502,
                        )

                    async for line in resp.aiter_lines():
                        if not line or not line.startswith("data: "):
                            continue
                        data_str = line[6:].strip()

                        try:
                            event = json.loads(data_str)
                            event_type = event.get("type")
                            if event_type == "content_block_delta":
                                delta = event.get("delta", {})
                                text_chunk = delta.get("text", "")
                                if text_chunk:
                                    yield StreamChunk(text=text_chunk, is_final=False)
                            elif event_type == "message_stop":
                                break
                        except json.JSONDecodeError:
                            continue

            except httpx.RequestError as exc:
                raise AppError(
                    code="AI_NETWORK_ERROR",
                    message=f"Anthropic network error: {exc}",
                    status_code=502,
                ) from exc

        yield StreamChunk(text="", is_final=True, finish_reason="stop")
