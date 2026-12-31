"""
Anthropic Claude LLM streaming adapter.

Communicates with Anthropic Messages API v1 using HTTPX streaming.
Zero heavy SDK dependencies; 100% async streaming compliant with LLMProvider.
"""

from __future__ import annotations

import base64
import json
import logging
from collections.abc import AsyncIterator
from typing import Any

import httpx

from api.ai.base import (
    ChatMessage,
    LLMProvider,
    StreamChunk,
    build_tool_call_records,
    execute_tool_calls,
    resolve_tool_spec,
    validate_inline_attachment_mime,
)
from api.core.errors import AppError, RateLimitError
from api.core.http_client import pooled_http_client

logger = logging.getLogger(__name__)


def _encode_anthropic_messages(messages: list[ChatMessage]) -> list[dict[str, Any]]:
    formatted: list[dict[str, Any]] = []
    for msg in messages:
        role = "user" if msg.role != "assistant" else "assistant"
        blocks: list[dict[str, Any]] = []
        for part in msg.parts:
            if part.get("type") != "inline_data":
                continue
            mime = validate_inline_attachment_mime(part.get("mime_type"))
            raw_data = part.get("data")
            if not isinstance(raw_data, (bytes, bytearray)):
                raise AppError(
                    code="INVALID_ATTACHMENT_DATA",
                    message="The attached file data is invalid. Please upload it again.",
                    status_code=422,
                )
            b64 = base64.b64encode(raw_data).decode("ascii")
            if mime.startswith("image/"):
                blocks.append(
                    {
                        "type": "image",
                        "source": {"type": "base64", "media_type": mime, "data": b64},
                    }
                )
            else:
                blocks.append(
                    {
                        "type": "document",
                        "source": {"type": "base64", "media_type": mime, "data": b64},
                    }
                )
        if blocks:
            blocks.append({"type": "text", "text": msg.content})
            formatted.append({"role": role, "content": blocks})
        else:
            formatted.append({"role": role, "content": msg.content})
    return formatted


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
        self._resolved_model = default_model
        self._endpoint = "https://api.anthropic.com/v1/messages"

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
        resolved_model = model if model.startswith("claude-") else self._default_model
        self._resolved_model = resolved_model
        formatted_messages = _encode_anthropic_messages(messages)

        headers = {
            "x-api-key": self._api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        anthropic_tools: list[dict[str, Any]] | None = None
        if tools and response_schema is None:
            anthropic_tools = [
                {
                    "name": spec.name,
                    "description": spec.description,
                    "input_schema": spec.parameters,
                }
                for name, raw in tools.items()
                for spec in [resolve_tool_spec(name, raw)]
            ]

        steps_limit = max(1, max_steps)
        cumulative_tokens = 0
        cumulative_usage: dict[str, int] = {}
        final_step = 1
        last_finish_reason = "stop"

        async with pooled_http_client() as client:
            for step in range(1, steps_limit + 1):
                final_step = step
                body: dict[str, Any] = {
                    "model": resolved_model,
                    "messages": formatted_messages,
                    "max_tokens": max_output_tokens or 8192,
                    "temperature": temperature,
                    "stream": True,
                }
                if system_prompt:
                    body["system"] = system_prompt
                if anthropic_tools:
                    body["tools"] = anthropic_tools

                blocks_by_idx: dict[int, dict[str, Any]] = {}
                step_tokens = 0
                step_usage: dict[str, int] = {}
                step_finish_reason = "stop"

                try:
                    async with client.stream(
                        "POST", self._endpoint, headers=headers, json=body, timeout=90.0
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
                            except json.JSONDecodeError:
                                continue

                            event_type = event.get("type")
                            if event_type == "content_block_start":
                                idx = int(event.get("index", 0))
                                block = event.get("content_block") or {}
                                btype = block.get("type")
                                if btype == "tool_use":
                                    blocks_by_idx[idx] = {
                                        "type": "tool_use",
                                        "id": block.get("id") or f"toolu_{step}_{idx}",
                                        "name": block.get("name") or "",
                                        "input_json": "",
                                    }
                                elif btype == "text":
                                    blocks_by_idx[idx] = {"type": "text", "text": ""}
                            elif event_type == "content_block_delta":
                                idx = int(event.get("index", 0))
                                delta = event.get("delta") or {}
                                dtype = delta.get("type")
                                if dtype == "text_delta" or "text" in delta:
                                    text_chunk = delta.get("text") or ""
                                    if text_chunk:
                                        blocks_by_idx.setdefault(idx, {"type": "text", "text": ""})
                                        blocks_by_idx[idx]["text"] += text_chunk
                                        yield StreamChunk(
                                            text=text_chunk,
                                            is_final=False,
                                            total_tokens=cumulative_tokens + step_tokens,
                                            step=step,
                                        )
                                elif dtype == "input_json_delta":
                                    partial = delta.get("partial_json") or ""
                                    if idx in blocks_by_idx:
                                        blocks_by_idx[idx]["input_json"] += partial
                            elif event_type in ("message_start", "message_delta"):
                                if event_type == "message_delta":
                                    delta_obj = event.get("delta") or {}
                                    if delta_obj.get("stop_reason") == "max_tokens":
                                        step_finish_reason = "max_tokens"
                                usage = (
                                    event.get("usage")
                                    or (event.get("message") or {}).get("usage")
                                    or {}
                                )
                                normalized = {
                                    "input_tokens": int(usage.get("input_tokens") or 0),
                                    "output_tokens": int(usage.get("output_tokens") or 0),
                                    "cache_read_input_tokens": int(
                                        usage.get("cache_read_input_tokens") or 0
                                    ),
                                    "cache_creation_input_tokens": int(
                                        usage.get("cache_creation_input_tokens") or 0
                                    ),
                                }
                                for metric, value in normalized.items():
                                    step_usage[metric] = max(step_usage.get(metric, 0), value)
                                step_tokens = max(
                                    step_tokens,
                                    normalized["input_tokens"]
                                    + normalized["output_tokens"]
                                    + normalized["cache_read_input_tokens"]
                                    + normalized["cache_creation_input_tokens"],
                                )
                            elif event_type == "message_stop":
                                break
                except httpx.RequestError as exc:
                    raise AppError(
                        code="AI_NETWORK_ERROR",
                        message=f"Anthropic network error: {exc}",
                        status_code=502,
                    ) from exc

                cumulative_tokens += step_tokens
                for metric, value in step_usage.items():
                    cumulative_usage[metric] = cumulative_usage.get(metric, 0) + value
                cumulative_usage["total_tokens"] = (
                    cumulative_usage.get("total_tokens", 0) + step_tokens
                )
                tool_blocks = [
                    blocks_by_idx[i]
                    for i in sorted(blocks_by_idx)
                    if blocks_by_idx[i].get("type") == "tool_use"
                ]

                if tool_blocks and tools and step < steps_limit:
                    pending_calls: list[tuple[str, str, dict[str, Any]]] = []
                    assistant_content: list[dict[str, Any]] = []
                    for i in sorted(blocks_by_idx):
                        blk = blocks_by_idx[i]
                        if blk.get("type") == "text" and blk.get("text"):
                            assistant_content.append({"type": "text", "text": blk["text"]})
                        elif blk.get("type") == "tool_use":
                            try:
                                parsed_input = json.loads(blk.get("input_json") or "{}")
                                if not isinstance(parsed_input, dict):
                                    parsed_input = {}
                            except json.JSONDecodeError:
                                parsed_input = {}
                            pending_calls.append((blk["id"], blk["name"], parsed_input))
                            assistant_content.append(
                                {
                                    "type": "tool_use",
                                    "id": blk["id"],
                                    "name": blk["name"],
                                    "input": parsed_input,
                                }
                            )

                    call_records = build_tool_call_records(pending_calls)
                    yield StreamChunk(
                        text="",
                        is_final=False,
                        finish_reason="tool_calls",
                        total_tokens=cumulative_tokens,
                        step=step,
                        tool_calls=call_records,
                    )
                    _, result_records = await execute_tool_calls(tools, pending_calls)
                    yield StreamChunk(
                        text="",
                        is_final=False,
                        finish_reason="tool_calls",
                        total_tokens=cumulative_tokens,
                        step=step,
                        tool_results=result_records,
                    )

                    formatted_messages.append({"role": "assistant", "content": assistant_content})
                    formatted_messages.append(
                        {
                            "role": "user",
                            "content": [
                                {
                                    "type": "tool_result",
                                    "tool_use_id": res["toolCallId"],
                                    "content": json.dumps(res["result"]),
                                }
                                for res in result_records
                            ],
                        }
                    )
                    continue

                last_finish_reason = "tool_calls" if tool_blocks else step_finish_reason
                break

        yield StreamChunk(
            text="",
            is_final=True,
            finish_reason=last_finish_reason,
            total_tokens=cumulative_tokens,
            usage=cumulative_usage,
            step=final_step,
        )
