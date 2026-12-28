"""
Shared OpenAI-compatible Chat Completions streaming + multi-step tool loop.

Used by OpenAIProvider and GroqProvider to avoid duplicating SSE parsing,
tool call accumulation, and attachment encoding.
"""

from __future__ import annotations

import asyncio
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
    """Extract PDF text, using bounded OCR when a page is image-only."""
    from api.core.config import settings
    from api.services.document_extraction_service import (
        DocumentExtractionError,
        extract_document_text,
    )

    try:
        pdf_text = extract_document_text(
            raw_data,
            filename="attachment.pdf",
            content_type="application/pdf",
            max_chars=settings.document_max_chars,
            max_pages=settings.document_max_pages,
            max_archive_bytes=settings.document_max_archive_bytes,
            ocr_languages=settings.document_ocr_languages,
            ocr_timeout_seconds=settings.document_ocr_timeout_seconds,
            ocr_dpi=settings.document_ocr_dpi,
        )
    except DocumentExtractionError as exc:
        raise AppError(code=exc.code, message=exc.message, status_code=422) from exc

    if not pdf_text:
        raise AppError(
            code="PDF_TEXT_NOT_AVAILABLE",
            message=(
                "No readable text was found in this PDF. Scanned or image-only pages require "
                "a clear scan and an available OCR engine."
            ),
            status_code=422,
        )
    return pdf_text


def _render_scanned_pdf_pages_for_vision(
    raw_data: bytes,
) -> tuple[str, list[tuple[int, bytes]]]:
    """Extract native PDF text and render image-only pages for vision-capable models."""
    from math import sqrt

    from api.core.config import settings
    from api.services.document_extraction_service import MAX_IMAGE_PIXELS, MAX_OCR_PAGES

    try:
        import fitz  # type: ignore[import-untyped]
    except ImportError as exc:
        raise AppError(
            code="PDF_VISION_UNAVAILABLE",
            message="Scanned PDF page recognition is unavailable on this server.",
            status_code=503,
        ) from exc

    try:
        document = fitz.open(stream=raw_data, filetype="pdf")
    except Exception as exc:
        raise AppError(
            code="PDF_EXTRACTION_FAILED",
            message="The PDF could not be opened. Try exporting it again.",
            status_code=422,
        ) from exc

    native_sections: list[str] = []
    rendered_pages: list[tuple[int, bytes]] = []
    total_rendered_bytes = 0
    try:
        page_count = min(len(document), settings.document_max_pages)
        scale_default = settings.document_ocr_dpi / 72.0
        for index in range(page_count):
            page = document[index]
            page_text = page.get_text()
            native_text = page_text.strip() if isinstance(page_text, str) else ""
            has_embedded_images = bool(page.get_images(full=True))
            if native_text:
                native_sections.append(f"[PDF page {index + 1}]\n{native_text}")
            if native_text and not (has_embedded_images and len(native_text) < 250):
                continue

            if len(rendered_pages) >= MAX_OCR_PAGES:
                raise AppError(
                    code="DOCUMENT_OCR_PAGE_LIMIT",
                    message=(
                        f"Scanned PDF recognition is limited to {MAX_OCR_PAGES} pages. "
                        "Split the document into smaller files and retry."
                    ),
                    status_code=422,
                )

            rect = page.rect
            width = float(rect.width)
            height = float(rect.height)
            if width <= 0 or height <= 0:
                raise AppError(
                    code="PDF_EXTRACTION_FAILED",
                    message="The PDF contains a page with invalid dimensions.",
                    status_code=422,
                )
            scale = min(scale_default, sqrt(MAX_IMAGE_PIXELS / (width * height)))
            pixmap = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
            page_bytes = pixmap.tobytes("png")
            total_rendered_bytes += len(page_bytes)
            if len(page_bytes) > 8 * 1024 * 1024 or total_rendered_bytes > 20 * 1024 * 1024:
                raise AppError(
                    code="PDF_VISION_SIZE_LIMIT",
                    message=(
                        "The scanned PDF pages are too large to process safely. "
                        "Try a lower-resolution scan or split the document."
                    ),
                    status_code=413,
                )
            rendered_pages.append((index + 1, page_bytes))
    except AppError:
        raise
    except Exception as exc:
        logger.exception("Scanned PDF page rendering failed")
        raise AppError(
            code="PDF_EXTRACTION_FAILED",
            message="The scanned PDF pages could not be prepared for recognition.",
            status_code=422,
        ) from exc
    finally:
        document.close()

    return "\n\n".join(native_sections), rendered_pages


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
                pdf_bytes = bytes(raw_data)
                extraction_error: AppError | None = None
                try:
                    pdf_text = _extract_pdf_text(pdf_bytes)
                except AppError as exc:
                    if exc.code not in {
                        "PDF_TEXT_NOT_AVAILABLE",
                        "DOCUMENT_OCR_UNAVAILABLE",
                        "DOCUMENT_OCR_TIMEOUT",
                        "DOCUMENT_OCR_FAILED",
                    }:
                        raise
                    extraction_error = exc
                    pdf_text = ""

                try:
                    native_text, scanned_pages = _render_scanned_pdf_pages_for_vision(pdf_bytes)
                except AppError:
                    if not pdf_text:
                        raise
                    logger.warning(
                        "Could not render scanned PDF pages; continuing with extracted text"
                    )
                    native_text, scanned_pages = "", []

                if pdf_text:
                    extra_text_parts.append(f"<attached_pdf>\n{pdf_text}\n</attached_pdf>")
                elif native_text:
                    extra_text_parts.append(f"<attached_pdf>\n{native_text}\n</attached_pdf>")

                for page_number, page_bytes in scanned_pages:
                    page_b64 = base64.b64encode(page_bytes).decode("ascii")
                    image_parts.append(
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/png;base64,{page_b64}",
                            },
                        }
                    )
                    extra_text_parts.append(
                        f"[Scanned PDF page {page_number} is attached as an image. "
                        "Read its handwriting, equations, labels, and layout directly.]"
                    )

                if not pdf_text and not native_text and not scanned_pages:
                    if extraction_error is not None:
                        raise extraction_error
                    raise AppError(
                        code="PDF_TEXT_NOT_AVAILABLE",
                        message="No readable text or scanned pages were found in this PDF.",
                        status_code=422,
                    )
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
    max_output_tokens: int | None,
    tools: dict[str, Any] | None,
    response_schema: type[Any] | None,
) -> AsyncIterator[StreamChunk]:
    formatted_messages = await asyncio.to_thread(_encode_messages, messages, system_prompt)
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
    cumulative_usage: dict[str, Any] = {}
    final_step = 1
    last_finish_reason = "stop"

    async with pooled_http_client() as client:
        for step in range(1, steps_limit + 1):
            final_step = step
            body: dict[str, Any] = {
                "model": model,
                "messages": formatted_messages,
                "max_tokens": max_output_tokens or 8192,
                "temperature": temperature,
                "stream": True,
                "stream_options": {"include_usage": True},
            }
            if response_schema is not None:
                body["response_format"] = {"type": "json_object"}
            if tool_schemas:
                body["tools"] = tool_schemas
                body["tool_choice"] = "auto"

            step_text = ""
            step_tokens = 0
            step_usage: dict[str, Any] = {}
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
                        if isinstance(usage_obj, dict):
                            prompt_tokens = int(usage_obj.get("prompt_tokens") or 0)
                            completion_tokens = int(usage_obj.get("completion_tokens") or 0)
                            prompt_details = usage_obj.get("prompt_tokens_details") or {}
                            completion_details = usage_obj.get("completion_tokens_details") or {}
                            normalized = {
                                "prompt_tokens": prompt_tokens,
                                "completion_tokens": completion_tokens,
                                "total_tokens": int(
                                    usage_obj.get("total_tokens")
                                    or prompt_tokens + completion_tokens
                                ),
                                "prompt_tokens_details": prompt_details,
                                "completion_tokens_details": completion_details,
                            }
                            step_usage.update(normalized)
                            step_tokens = max(step_tokens, normalized["total_tokens"])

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
            for metric, value in step_usage.items():
                if isinstance(value, dict):
                    previous = cumulative_usage.get(metric, {})
                    cumulative_usage[metric] = {
                        key: previous.get(key, 0) + item if isinstance(item, (int, float)) else item
                        for key, item in value.items()
                    }
                else:
                    cumulative_usage[metric] = cumulative_usage.get(metric, 0) + value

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
        usage=cumulative_usage,
        step=final_step,
    )
