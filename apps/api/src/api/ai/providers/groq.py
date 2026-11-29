"""
Groq LLM streaming adapter.

Communicates with Groq via its OpenAI-compatible REST API using HTTPX streaming.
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


class GroqProvider(LLMProvider):
    """
    Groq streaming provider adapter.

    High-speed inference provider supporting LLaMA-3.3-70b, Mixtral, etc.
    """

    def __init__(self, api_key: str, default_model: str = "llama-3.3-70b-versatile") -> None:
        if not api_key:
            raise ValueError("GROQ_API_KEY must not be empty.")
        self._api_key = api_key
        self._default_model = default_model
        self._endpoint = "https://api.groq.com/openai/v1/chat/completions"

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
        if system_prompt:
            formatted_messages.append({"role": "system", "content": system_prompt})
        for msg in messages:
            formatted_messages.append({"role": msg.role, "content": msg.content})

        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        body: dict[str, Any] = {
            "model": resolved_model,
            "messages": formatted_messages,
            "temperature": temperature,
            "stream": True,
        }
        if response_schema is not None:
            body["response_format"] = {"type": "json_object"}

        async with httpx.AsyncClient(timeout=60.0) as client:
            try:
                async with client.stream(
                    "POST", self._endpoint, headers=headers, json=body
                ) as resp:
                    if resp.status_code == 429:
                        raise RateLimitError("Groq rate limit exceeded.")
                    if resp.status_code >= 400:
                        err_text = await resp.aread()
                        logger.error(
                            "Groq error %d: %s",
                            resp.status_code,
                            err_text.decode("utf-8", errors="ignore"),
                        )
                        raise AppError(
                            code="AI_PROVIDER_ERROR",
                            message=f"Groq returned {resp.status_code}",
                            status_code=502,
                        )

                    async for line in resp.aiter_lines():
                        if not line or not line.startswith("data: "):
                            continue
                        data_str = line[6:].strip()
                        if data_str == "[DONE]":
                            break

                        try:
                            chunk_data = json.loads(data_str)
                            choices = chunk_data.get("choices", [])
                            if choices:
                                delta = choices[0].get("delta", {})
                                text_chunk = delta.get("content", "")
                                if text_chunk:
                                    yield StreamChunk(text=text_chunk, is_final=False)
                        except json.JSONDecodeError:
                            continue

            except httpx.RequestError as exc:
                raise AppError(
                    code="AI_NETWORK_ERROR", message=f"Groq network error: {exc}", status_code=502
                ) from exc

        yield StreamChunk(text="", is_final=True, finish_reason="stop")
