"""
Shared OpenAI-compatible Chat Completions streaming + multi-step tool loop.

Used by OpenAIProvider and GroqProvider to avoid duplicating SSE parsing,
tool call accumulation, and attachment encoding.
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
    StreamChunk,
    build_tool_call_records,
    execute_tool_calls,
    resolve_tool_spec,
    validate_inline_attachment_mime,
)
from api.core.errors import AppError, RateLimitError
from api.core.http_client import pooled_http_client

logger = logging.getLogger(__name__)


def _extract_pdf_text(raw_data: bytes) -> str:
    """Extract text for OpenAI-compatible providers, which lack native PDF input."""
    try:
        import fitz  # type: ignore[import-untyped]
    except ImportError as exc:
        raise AppError(
            code="ATTACHMENT_PROCESSING_UNAVAILABLE",
            message="PDF text extraction is unavailable for the selected AI provider.",
            status_code=422,
        ) from exc

    try:
        pdf_doc = fitz.open(stream=raw_data, filetype="pdf")
        try:
            pages = []
            for index in range(min(len(pdf_doc), 30)):
                extracted_text = pdf_doc[index].get_text("text")
                page_text = extracted_text.strip() if isinstance(extracted_text, str) else ""
                if page_text:
                    pages.append(f"[PDF page {index + 1}]\n{page_text}")
            pdf_text = "\n\n".join(pages).strip()[:40_000]
        finally:
            pdf_doc.close()
    except Exception as exc:
        raise AppError(
            code="ATTACHMENT_PROCESSING_FAILED",
            message="The selected AI provider could not read this PDF. Try exporting it again.",
            status_code=422,
        ) from exc

    if not pdf_text:
        raise AppError(
            code="PDF_TEXT_NOT_AVAILABLE",
            message=(
                "The selected AI provider can read text-based PDFs but cannot interpret "
                "this scanned or image-only PDF. Use an OCR-processed PDF or upload its pages "
                "as images."
            ),
            status_code=422,
        )
    return pdf_text


def _encode_messages(messages: list[ChatMessage], system_prompt: str) -> list[dict[str, Any]]:
    formatted: list[dict[str, Any]] = []
    if system_prompt:
        formatted.append({"role": "system", "content": system_prompt})

    for msg in messages:
        image_parts: list[dict[str, Any]] = []
        extra_text_parts: list[str] = []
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
            if mime.startswith("image/"):
                b64 = base64.b64encode(raw_data).decode("ascii")
                image_parts.append(
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{mime};base64,{b64}"},
                    }
                )
            else:
                pdf_text = _extract_pdf_text(bytes(raw_data))
                extra_text_parts.append(f"<attached_pdf>\n{pdf_text}\n</attached_pdf>")
        combined_text = (
            f"{msg.content}\n\n" + "\n\n".join(extra_text_parts)
            if extra_text_parts
            else msg.content
        )
        if image_parts:
            formatted.append(
                {
                    "role": msg.role,
                    "content": [*image_parts, {"type": "text", "text": combined_text}],
                }
            )
        else:
            formatted.append({"role": msg.role, "content": combined_text})
    return formatted


async def stream_openai_compatible(
    *,
    provider_name: str,
    endpoint: str,
    api_key: str,
    model: str,
    messages: list[ChatMessage],
    system_prompt: str,
    temperature: float,
    max_steps: int,
    tools: dict[str, Any] | None,
    response_schema: type[Any] | None,
) -> AsyncIterator[StreamChunk]:
    formatted_messages = _encode_messages(messages, system_prompt)
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    tool_schemas: list[dict[str, Any]] | None = None
    if tools and response_schema is None:
        tool_schemas = [
            {
                "type": "function",
                "function": {
                    "name": spec.name,
                    "description": spec.description,
                    "parameters": spec.parameters,
                },
            }
            for name, raw in tools.items()
            for spec in [resolve_tool_spec(name, raw)]
        ]

    steps_limit = max(1, max_steps)
    cumulative_tokens = 0
    final_step = 1
    last_finish_reason = "stop"

    async with pooled_http_client() as client:
        for step in range(1, steps_limit + 1):
            final_step = step
            body: dict[str, Any] = {
                "model": model,
                "messages": formatted_messages,
                "max_tokens": 8192,
                "temperature": temperature,
                "stream": True,
            }
            if response_schema is not None:
                body["response_format"] = {"type": "json_object"}
            if tool_schemas:
                body["tools"] = tool_schemas
                body["tool_choice"] = "auto"

            step_text = ""
            step_tokens = 0
            step_finish_reason = "stop"
            tool_acc: dict[int, dict[str, str]] = {}

            try:
                async with client.stream(
                    "POST", endpoint, headers=headers, json=body, timeout=60.0
                ) as resp:
                    if resp.status_code == 429:
                        raise RateLimitError(f"{provider_name} rate limit exceeded.")
                    if resp.status_code >= 400:
                        err_text = await resp.aread()
                        logger.error(
                            "%s error %d: %s",
                            provider_name,
                            resp.status_code,
                            err_text.decode("utf-8", errors="ignore"),
                        )
                        raise AppError(
                            code="AI_PROVIDER_ERROR",
                            message=f"{provider_name} returned {resp.status_code}",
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
                        except json.JSONDecodeError:
                            continue

                        usage_obj = chunk_data.get("usage")
                        if isinstance(usage_obj, dict) and usage_obj.get("total_tokens"):
                            step_tokens = int(usage_obj["total_tokens"])

                        choices = chunk_data.get("choices", [])
                        if not choices:
                            continue
                        raw_fr = choices[0].get("finish_reason")
                        if raw_fr in ("length", "max_tokens"):
                            step_finish_reason = "max_tokens"
                        delta = choices[0].get("delta", {})

                        text_chunk = delta.get("content") or ""
                        if text_chunk:
                            step_text += text_chunk
                            yield StreamChunk(
                                text=text_chunk,
                                is_final=False,
                                total_tokens=cumulative_tokens + step_tokens,
                                step=step,
                            )

                        for tc in delta.get("tool_calls") or []:
                            idx = int(tc.get("index", 0))
                            entry = tool_acc.setdefault(
                                idx,
                                {
                                    "id": tc.get("id") or f"call_{step}_{idx}",
                                    "name": "",
                                    "arguments": "",
                                },
                            )
                            if tc.get("id"):
                                entry["id"] = str(tc["id"])
                            fn = tc.get("function") or {}
                            if fn.get("name"):
                                entry["name"] += str(fn["name"])
                            if fn.get("arguments"):
                                entry["arguments"] += str(fn["arguments"])
            except httpx.RequestError as exc:
                raise AppError(
                    code="AI_NETWORK_ERROR",
                    message=f"{provider_name} network error: {exc}",
                    status_code=502,
                ) from exc

            cumulative_tokens += step_tokens

            if tool_acc and tools and step < steps_limit:
                ordered = [tool_acc[i] for i in sorted(tool_acc)]
                pending_calls: list[tuple[str, str, dict[str, Any]]] = []
                assistant_calls: list[dict[str, Any]] = []
                for tc in ordered:
                    try:
                        parsed_args = json.loads(tc["arguments"] or "{}")
                        if not isinstance(parsed_args, dict):
                            parsed_args = {}
                    except json.JSONDecodeError:
                        parsed_args = {}
                    pending_calls.append((tc["id"], tc["name"], parsed_args))
                    assistant_calls.append(
                        {
                            "id": tc["id"],
                            "type": "function",
                            "function": {
                                "name": tc["name"],
                                "arguments": tc["arguments"] or "{}",
                            },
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

                formatted_messages.append(
                    {
                        "role": "assistant",
                        "content": step_text or None,
                        "tool_calls": assistant_calls,
                    }
                )
                for res in result_records:
                    formatted_messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": res["toolCallId"],
                            "content": json.dumps(res["result"]),
                        }
                    )
                continue

            last_finish_reason = "tool_calls" if tool_acc else step_finish_reason
            break

    yield StreamChunk(
        text="",
        is_final=True,
        finish_reason=last_finish_reason,
        total_tokens=cumulative_tokens,
        step=final_step,
    )
