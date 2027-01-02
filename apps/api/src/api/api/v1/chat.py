"""
SSE chat streaming pipeline for POST /v1/chat/{thread_id}/message.

Architecture:
  1. Auth & ownership check (get_current_principal + thread lookup)
  2. Persist user message to DB (pre-stream)
  3. Load profile + run RAG using a request-scoped async database session
  4. Build prompt via prompt_builder.build_chat_messages
  5. Create an assistant row and persist stream checkpoints
  6. Finalize the assistant message + AuditLog after generation

SSE wire format is compatible with the Vercel AI SDK useChat() hook:
  data: <json>\n\n
  data: [DONE]\n\n

All secrets come from environment variables. No LLM SDK is imported in this
file — only the LLMProvider protocol and its factory.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import logging
import re
import time
import uuid
from collections.abc import AsyncGenerator, AsyncIterator, Mapping, Sequence
from datetime import UTC, datetime
from html import escape
from typing import Any
from urllib.parse import unquote, urlparse

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import StreamingResponse
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from api.ai.base import ChatMessage, get_provider_models
from api.ai.factory import get_task_llm_provider
from api.ai.prompt_builder import (
    PROMPT_VERSION,
    SYSTEM_PROMPT,
    build_chat_messages,
    sanitize_curriculum,
    sanitize_user_input,
)
from api.ai.title_generator import extract_fallback_title
from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.config import settings
from api.core.dependencies import get_db, get_redis
from api.core.errors import (
    AppError,
    ConflictError,
    PayloadTooLargeError,
    ServiceUnavailableError,
    UnprocessableEntityError,
    request_id_ctx,
)
from api.core.http_client import get_http_client
from api.db.models.audit import AuditLog
from api.db.repositories.identity_repository import IdentityRepository
from api.db.repositories.learning_repository import LearningRepository
from api.db.session import set_rls_service_context
from api.schemas.learning import (
    ChatAttachmentDownloadUrlResponse,
    ChatAttachmentUploadResponse,
    EscalationRequest,
    SendMessageRequest,
)
from api.services.audio_transcription_service import (
    SUPPORTED_AUDIO_MIME_TYPES,
    has_valid_audio_signature,
    transcribe_audio_attachment,
)
from api.services.document_extraction_service import (
    DocumentExtractionError,
    extract_document_text,
)
from api.services.knowledge_service import KnowledgeService
from api.services.rate_limiter_service import RateLimiterService, resolve_user_plan_key
from api.services.safety_service import SafetyService

router = APIRouter(tags=["chat"])
logger = logging.getLogger(__name__)


def _log_chat_timing(stage: str, started_at: float, **details: object) -> None:
    logger.info(
        "[chat.performance] stage=%s duration_ms=%.2f request_id=%s details=%s",
        stage,
        (time.perf_counter() - started_at) * 1000,
        request_id_ctx.get() or "-",
        details or "-",
    )


# Whitelist of model identifiers clients may request via the request body.
# Adding a new model: append here + configure in .env.
_ALLOWED_MODELS: frozenset[str] = frozenset(
    {
        # Google Gemini
        "gemini-2.5-flash",
        "gemini-2.5-pro",
        "gemini-2.0-flash",
        # Groq
        "llama-3.3-70b-versatile",
        "llama-3.1-8b-instant",
        "openai/gpt-oss-120b",
        "mixtral-8x7b-32768",
        # Anthropic
        "claude-3-5-sonnet-20241022",
        "claude-3-5-haiku-20241022",
        "claude-3-opus-20240229",
        # OpenAI
        "gpt-4o",
        "gpt-4o-mini",
        "o1-preview",
        "o1-mini",
    }
)
_DEFAULT_MODEL = "gemini-2.5-flash"

_CHAT_LOCK_TTL_SECONDS = 300
_CHAT_LOCK_RENEW_INTERVAL_SECONDS = 60


def _resolve_chat_model(requested_model: str | None) -> str:
    """Resolve a whitelisted model only within the configured provider family."""
    requested = requested_model if requested_model in _ALLOWED_MODELS else None
    provider = settings.llm_provider.lower()

    if provider == "fallback":
        return requested or settings.gemini_model or _DEFAULT_MODEL

    if provider == "groq" and settings.groq_api_key:
        prefixes = ("llama-", "mixtral-", "gemma", "qwen/", "openai/")
        return requested if requested and requested.startswith(prefixes) else settings.groq_model
    if provider == "anthropic" and settings.anthropic_api_key:
        return (
            requested if requested and requested.startswith("claude-") else settings.anthropic_model
        )
    if provider == "openai" and settings.openai_api_key:
        prefixes = ("gpt-", "o1", "o3", "o4", "chatgpt-")
        return requested if requested and requested.startswith(prefixes) else settings.openai_model

    # The factory falls back to Gemini when a named provider has no configured key.
    return (
        requested
        if requested and requested.startswith("gemini-")
        else settings.gemini_model or _DEFAULT_MODEL
    )


# 15 MB max file attachment limit for chat
MAX_CHAT_ATTACHMENT_BYTES = 15 * 1024 * 1024


MAX_EXTRACTED_ATTACHMENT_CHARS = 40_000


def _format_sheet_rows_as_markdown(rows: list[list[str]], max_chars: int) -> str:
    """Format spreadsheet rows into a compact Markdown table."""
    if not rows:
        return ""
    max_cols = min(max(len(r) for r in rows), 24)
    if max_cols == 0:
        return ""
    lines: list[str] = []
    total = 0
    for r_idx, row in enumerate(rows):
        padded = [
            (row[c] if c < len(row) else "").replace("|", "\\|").replace("\n", " ").strip()
            for c in range(max_cols)
        ]
        line = "| " + " | ".join(padded) + " |"
        if total + len(line) + 1 > max_chars:
            lines.append("... (truncated)")
            break
        lines.append(line)
        total += len(line) + 1
        if r_idx == 0:
            sep = "| " + " | ".join(["---"] * max_cols) + " |"
            lines.append(sep)
            total += len(sep) + 1
    return "\n".join(lines)


def _col_index_from_ref(cell_ref: str) -> int:
    col = 0
    for ch in cell_ref:
        if "A" <= ch <= "Z":
            col = col * 26 + (ord(ch) - ord("A") + 1)
        elif "a" <= ch <= "z":
            col = col * 26 + (ord(ch) - ord("a") + 1)
        else:
            break
    return max(0, col - 1)


def _extract_xlsx_text(data: bytes) -> str:
    """Extract sheets and cell values from an .xlsx workbook (Excel / exported Google Sheet)."""
    import io
    import zipfile
    from xml.etree import ElementTree

    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            total_uncompressed = sum(info.file_size for info in zf.infolist())
            if total_uncompressed > 50 * 1024 * 1024:
                return ""

            shared_strings: list[str] = []
            if "xl/sharedStrings.xml" in zf.namelist():
                ss_root = ElementTree.fromstring(zf.read("xl/sharedStrings.xml"))
                for si in ss_root.iter():
                    if si.tag.endswith("}si") or si.tag == "si":
                        txt = "".join(
                            node.text or ""
                            for node in si.iter()
                            if node.tag.endswith("}t") or node.tag == "t"
                        )
                        shared_strings.append(txt)

            sheet_names: list[str] = []
            if "xl/workbook.xml" in zf.namelist():
                wb_root = ElementTree.fromstring(zf.read("xl/workbook.xml"))
                for elem in wb_root.iter():
                    if elem.tag.endswith("}sheet") or elem.tag == "sheet":
                        name = elem.attrib.get("name")
                        if name:
                            sheet_names.append(name)

            sheet_paths = sorted(
                name for name in zf.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", name)
            )
            if not sheet_paths:
                return ""

            sections: list[str] = []
            remaining = MAX_EXTRACTED_ATTACHMENT_CHARS
            for idx, path in enumerate(sheet_paths):
                if remaining <= 200:
                    break
                s_root = ElementTree.fromstring(zf.read(path))
                rows: list[list[str]] = []
                for row_el in s_root.iter():
                    if not (row_el.tag.endswith("}row") or row_el.tag == "row"):
                        continue
                    row_vals: list[str] = []
                    for cell in row_el:
                        if not (cell.tag.endswith("}c") or cell.tag == "c"):
                            continue
                        ref = cell.attrib.get("r", "")
                        col_idx = _col_index_from_ref(ref) if ref else len(row_vals)
                        while len(row_vals) <= col_idx:
                            row_vals.append("")
                        cell_type = cell.attrib.get("t", "")
                        val = ""
                        if cell_type == "inlineStr":
                            val = "".join(
                                n.text or ""
                                for n in cell.iter()
                                if n.tag.endswith("}t") or n.tag == "t"
                            )
                        else:
                            v_el = next(
                                (n for n in cell if n.tag.endswith("}v") or n.tag == "v"),
                                None,
                            )
                            if v_el is not None and v_el.text is not None:
                                if cell_type == "s":
                                    try:
                                        val = shared_strings[int(v_el.text)]
                                    except (ValueError, IndexError):
                                        val = v_el.text
                                elif cell_type == "b":
                                    val = "TRUE" if v_el.text == "1" else "FALSE"
                                else:
                                    val = v_el.text
                        row_vals[col_idx] = val
                    if any(v.strip() for v in row_vals):
                        rows.append(row_vals)
                if rows:
                    label = sheet_names[idx] if idx < len(sheet_names) else f"Sheet {idx + 1}"
                    table = _format_sheet_rows_as_markdown(rows, remaining - 64)
                    block = f"### {label}\n{table}"
                    sections.append(block)
                    remaining -= len(block) + 2
            return "\n\n".join(sections).strip()[:MAX_EXTRACTED_ATTACHMENT_CHARS]
    except Exception:
        logger.exception("XLSX extraction failed")
        return ""


def _extract_ods_text(data: bytes) -> str:
    """Extract sheets and cell values from an .ods spreadsheet (LibreOffice / Google Sheet)."""
    import io
    import zipfile
    from xml.etree import ElementTree

    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            total_uncompressed = sum(info.file_size for info in zf.infolist())
            if total_uncompressed > 50 * 1024 * 1024 or "content.xml" not in zf.namelist():
                return ""
            root = ElementTree.fromstring(zf.read("content.xml"))
            sections: list[str] = []
            remaining = MAX_EXTRACTED_ATTACHMENT_CHARS
            table_idx = 0
            for tbl in root.iter():
                if not tbl.tag.endswith("}table"):
                    continue
                table_idx += 1
                if remaining <= 200:
                    break
                name = next(
                    (v for k, v in tbl.attrib.items() if k.endswith("}name") or k == "name"),
                    f"Sheet {table_idx}",
                )
                rows: list[list[str]] = []
                for row_el in tbl:
                    if not row_el.tag.endswith("}table-row"):
                        continue
                    row_vals: list[str] = []
                    for cell in row_el:
                        if not cell.tag.endswith("}table-cell"):
                            continue
                        repeat_raw = next(
                            (
                                v
                                for k, v in cell.attrib.items()
                                if k.endswith("}number-columns-repeated")
                            ),
                            "1",
                        )
                        repeat = min(max(1, int(repeat_raw) if repeat_raw.isdigit() else 1), 24)
                        txt = " ".join(
                            "".join(p.itertext()).strip() for p in cell if p.tag.endswith("}p")
                        ).strip()
                        if not txt and repeat >= 8:
                            continue
                        row_vals.extend([txt] * repeat)
                    if any(v for v in row_vals):
                        rows.append(row_vals)
                if rows:
                    table = _format_sheet_rows_as_markdown(rows, remaining - 64)
                    block = f"### {name}\n{table}"
                    sections.append(block)
                    remaining -= len(block) + 2
            return "\n\n".join(sections).strip()[:MAX_EXTRACTED_ATTACHMENT_CHARS]
    except Exception:
        logger.exception("ODS extraction failed")
        return ""


def _extract_csv_text(data: bytes, delimiter: str = ",") -> str:
    """Parse UTF-8 CSV or TSV into a Markdown table for reliable LLM comprehension."""
    import csv
    import io

    text = data.decode("utf-8-sig", errors="replace")
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    rows = [row for row in reader if any(cell.strip() for cell in row)]
    if not rows:
        return text.strip()[:MAX_EXTRACTED_ATTACHMENT_CHARS]
    return _format_sheet_rows_as_markdown(rows, MAX_EXTRACTED_ATTACHMENT_CHARS)


def _extract_docx_text(data: bytes) -> str:
    """Extract DOCX text and OCR embedded images through the shared pipeline."""
    from api.core.config import settings
    from api.services.document_extraction_service import (
        DocumentExtractionError,
        extract_document_text,
    )

    try:
        return extract_document_text(
            data,
            filename="attachment.docx",
            content_type=(
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            ),
            max_chars=MAX_EXTRACTED_ATTACHMENT_CHARS,
            max_pages=settings.document_max_pages,
            max_archive_bytes=settings.document_max_archive_bytes,
            ocr_languages=settings.document_ocr_languages,
            ocr_timeout_seconds=settings.document_ocr_timeout_seconds,
            ocr_dpi=settings.document_ocr_dpi,
        )
    except DocumentExtractionError as exc:
        raise AppError(code=exc.code, message=exc.message, status_code=422) from exc


async def fetch_attachment(url: str, user_id: uuid.UUID) -> tuple[bytes, str]:
    """Fetch a signed Supabase chat attachment, blocking SSRF and cross-user paths."""
    supabase_host = urlparse(settings.supabase_url).hostname
    bucket = settings.s3_bucket or "gilani"
    parsed = urlparse(url)
    try:
        parsed_port = parsed.port
    except ValueError:
        parsed_port = -1
    path_segments = unquote(parsed.path).split("/")
    expected_segments = [
        "",
        "storage",
        "v1",
        "object",
        "sign",
        bucket,
        "chat-attachments",
        str(user_id),
    ]
    if (
        not supabase_host
        or parsed.scheme != "https"
        or parsed.hostname != supabase_host
        or parsed.username is not None
        or parsed.password is not None
        or parsed_port not in (None, 443)
        or path_segments[: len(expected_segments)] != expected_segments
        or len(path_segments) != len(expected_segments) + 1
        or not path_segments[-1]
        or path_segments[-1] in {".", ".."}
        or "\\" in path_segments[-1]
    ):
        raise UnprocessableEntityError("Invalid attachment URL.")

    client = get_http_client()
    chunks: list[bytes] = []
    total_bytes = 0
    async with client.stream("GET", url, timeout=10.0, follow_redirects=False) as resp:
        if resp.status_code != 200:
            raise UnprocessableEntityError("Could not fetch attachment.")
        content_length = resp.headers.get("content-length")
        if (
            content_length
            and content_length.isdigit()
            and int(content_length) > MAX_CHAT_ATTACHMENT_BYTES
        ):
            raise PayloadTooLargeError("Attachment too large.")
        async for chunk in resp.aiter_bytes():
            total_bytes += len(chunk)
            if total_bytes > MAX_CHAT_ATTACHMENT_BYTES:
                raise PayloadTooLargeError("Attachment too large.")
            chunks.append(chunk)
        raw_ct = resp.headers.get("content-type", "application/octet-stream")

    data = b"".join(chunks)
    mime = raw_ct.split(";")[0].strip().lower()
    signatures = {
        "application/pdf": data.startswith(b"%PDF-"),
        "image/jpeg": data.startswith(b"\xff\xd8\xff"),
        "image/png": data.startswith(b"\x89PNG\r\n\x1a\n"),
        "image/webp": len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP",
        "image/gif": data.startswith((b"GIF87a", b"GIF89a")),
    }
    if mime in signatures and not signatures[mime]:
        raise UnprocessableEntityError("Attachment contents do not match the declared file type.")
    if mime.startswith("audio/") and not has_valid_audio_signature(data, mime):
        raise UnprocessableEntityError("Audio contents do not match the declared file type.")
    if mime in {"text/plain", "text/markdown", "text/csv", "text/tab-separated-values"}:
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise UnprocessableEntityError("Text attachments must be valid UTF-8.") from exc
    if mime in {
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/vnd.oasis.opendocument.spreadsheet",
    } and not data.startswith(b"PK\x03\x04"):
        raise UnprocessableEntityError(
            "Attachment contents do not match the declared spreadsheet type."
        )
    if mime == ("application/vnd.openxmlformats-officedocument.wordprocessingml.document"):
        KnowledgeService._validate_upload(
            filename="attachment.docx",
            content_type=mime,
            data=data,
        )
    return data, mime


def _collect_chat_attachment_records(
    stored_messages: Sequence[object],
    payload: SendMessageRequest,
) -> list[dict[str, str]]:
    """Resolve durable file IDs or legacy URLs from the current/latest attached user turn."""
    records: list[dict[str, str]] = []
    seen: set[str] = set()

    def add(
        *,
        file_id: object = None,
        url: str | None = None,
        filename: str | None = None,
        content_type: str | None = None,
    ) -> None:
        normalized_id = str(file_id) if file_id else ""
        normalized_url = (url or "").strip()
        identity = normalized_id or normalized_url
        if not identity or identity in seen or len(records) >= 5:
            return
        seen.add(identity)
        fallback_name = normalized_url.rstrip("/").split("/")[-1].split("?")[0]
        record = {
            "type": "attachment",
            "filename": (filename or "").strip() or fallback_name or "attachment",
        }
        if normalized_id:
            record["file_id"] = normalized_id
        if normalized_url:
            record["url"] = normalized_url
        if content_type:
            record["content_type"] = content_type.strip().lower()
        records.append(record)

    for attachment in getattr(payload, "attachments", []) or []:
        add(
            file_id=attachment.file_id,
            url=attachment.url,
            filename=attachment.filename,
            content_type=attachment.content_type,
        )
    add(
        url=payload.attachment_url,
        filename=payload.attachment_filename,
        content_type=payload.attachment_content_type,
    )
    if records:
        return records

    for message in reversed(stored_messages):
        if getattr(message, "role", None) != "user":
            continue
        found: list[dict[str, str]] = []
        for part in getattr(message, "parts", None) or []:
            if not isinstance(part, Mapping) or part.get("type") != "attachment":
                continue
            file_id = part.get("file_id")
            url = part.get("url")
            if (isinstance(file_id, str) and file_id) or (isinstance(url, str) and url.strip()):
                item: dict[str, str] = {"type": "attachment"}
                if isinstance(file_id, str):
                    item["file_id"] = file_id
                if isinstance(url, str):
                    item["url"] = url.strip()
                filename = part.get("filename")
                if isinstance(filename, str):
                    item["filename"] = filename
                content_type = part.get("content_type")
                if isinstance(content_type, str):
                    item["content_type"] = content_type
                found.append(item)
                if len(found) >= 5:
                    break
        if found:
            for item in found:
                add(
                    file_id=item.get("file_id"),
                    url=item.get("url"),
                    filename=item.get("filename"),
                    content_type=item.get("content_type"),
                )
            return records
    return records


def _collect_chat_attachment_refs(
    stored_messages: Sequence[object],
    payload: SendMessageRequest,
) -> list[tuple[str, str]]:
    """Compatibility helper for tests and legacy URL-only attachments."""
    return [
        (record["url"], record["filename"])
        for record in _collect_chat_attachment_records(stored_messages, payload)
        if record.get("url")
    ]


def _validate_stored_attachment(data: bytes, mime: str) -> None:
    """Apply size, MIME allowlist, and basic signature checks to private storage bytes."""
    if len(data) > MAX_CHAT_ATTACHMENT_BYTES:
        raise PayloadTooLargeError("Attachment too large.")
    if mime not in ALLOWED_ATTACHMENT_MIME_TYPES:
        raise UnprocessableEntityError("Unsupported attachment type.")
    signatures = {
        "application/pdf": data.startswith(b"%PDF-"),
        "image/jpeg": data.startswith(b"\xff\xd8\xff"),
        "image/png": data.startswith(b"\x89PNG\r\n\x1a\n"),
        "image/webp": len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP",
        "image/gif": data.startswith((b"GIF87a", b"GIF89a")),
    }
    if mime in signatures and not signatures[mime]:
        raise UnprocessableEntityError("Attachment contents do not match the declared file type.")
    if mime.startswith("audio/") and not has_valid_audio_signature(data, mime):
        raise UnprocessableEntityError("Audio contents do not match the declared file type.")
    if mime in {"text/plain", "text/markdown", "text/csv", "text/tab-separated-values"}:
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise UnprocessableEntityError("Text attachments must be valid UTF-8.") from exc
    if mime in {
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/vnd.oasis.opendocument.spreadsheet",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    } and not data.startswith(b"PK\x03\x04"):
        raise UnprocessableEntityError("Attachment contents do not match the declared file type.")


def _collect_stored_chat_audio_transcripts(stored_messages: Sequence[Any]) -> dict[str, str]:
    """Read hidden transcripts from the newest user turn for retry without re-transcribing."""
    for stored in reversed(stored_messages):
        if getattr(stored, "role", None) != "user":
            continue
        transcripts: dict[str, str] = {}
        for part in getattr(stored, "parts", None) or []:
            if not isinstance(part, dict) or part.get("type") != "audio_transcript":
                continue
            identity = part.get("file_id") or part.get("url") or ""
            transcript = part.get("text")
            if identity and isinstance(transcript, str):
                transcripts[identity] = transcript
        return transcripts
    return {}


async def _transcribe_chat_audio_attachments(
    records: Sequence[Mapping[str, str]],
    user_id: uuid.UUID,
    db: AsyncSession,
    existing_transcripts: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Transcribe audio for hidden chat context without indexing it into personal RAG."""
    transcripts: dict[str, str] = {}
    for record in records:
        identity = record.get("file_id") or record.get("url") or ""
        mime_hint = (record.get("content_type") or "").strip().lower()
        if not identity or not mime_hint.startswith("audio/"):
            continue
        if existing_transcripts is not None and identity in existing_transcripts:
            transcripts[identity] = existing_transcripts[identity]
            continue

        filename = record.get("filename", "audio attachment")
        file_id = record.get("file_id")
        if file_id:
            try:
                parsed_file_id = uuid.UUID(file_id)
            except ValueError as exc:
                raise UnprocessableEntityError("Invalid attachment reference.") from exc
            from api.storage.factory import get_storage_adapter

            storage_key = f"chat-attachments/{user_id}/{parsed_file_id}"
            data = await get_storage_adapter().get_object(key=storage_key)
            mime = mime_hint
            _validate_stored_attachment(data, mime)
        else:
            data, mime = await fetch_attachment(record.get("url", ""), user_id)

        if mime not in SUPPORTED_AUDIO_MIME_TYPES:
            raise UnprocessableEntityError("Unsupported audio attachment type.")
        transcripts[identity] = await transcribe_audio_attachment(
            data,
            mime,
            filename,
            db=db,
            user_id=user_id,
        )

    return transcripts


def _collect_stored_chat_image_transcripts(stored_messages: Sequence[Any]) -> dict[str, str]:
    """Read hidden image transcripts from the newest user turn for retry."""
    for stored in reversed(stored_messages):
        if getattr(stored, "role", None) != "user":
            continue
        transcripts: dict[str, str] = {}
        for part in getattr(stored, "parts", None) or []:
            if not isinstance(part, dict) or part.get("type") != "image_transcript":
                continue
            identity = part.get("file_id") or part.get("url") or ""
            transcript = part.get("text")
            if identity and isinstance(transcript, str):
                transcripts[identity] = transcript
        return transcripts
    return {}


async def _recognize_chat_image_attachments(
    records: Sequence[Mapping[str, str]],
    user_id: uuid.UUID,
    existing_transcripts: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Recognize handwriting for hidden conversation context, not personal RAG."""
    transcripts: dict[str, str] = {}
    for record in records:
        identity = record.get("file_id") or record.get("url") or ""
        mime_hint = (record.get("content_type") or "").strip().lower()
        if not identity or not mime_hint.startswith("image/"):
            continue
        if existing_transcripts is not None and identity in existing_transcripts:
            transcripts[identity] = existing_transcripts[identity]
            continue

        filename = record.get("filename", "image attachment")
        file_id = record.get("file_id")
        if file_id:
            try:
                parsed_file_id = uuid.UUID(file_id)
            except ValueError as exc:
                raise UnprocessableEntityError("Invalid attachment reference.") from exc
            from api.storage.factory import get_storage_adapter

            storage_key = f"chat-attachments/{user_id}/{parsed_file_id}"
            data = await get_storage_adapter().get_object(key=storage_key)
            mime = mime_hint
            _validate_stored_attachment(data, mime)
        else:
            data, mime = await fetch_attachment(record.get("url", ""), user_id)

        if not mime.startswith("image/"):
            continue
        try:
            transcripts[identity] = await asyncio.to_thread(
                extract_document_text,
                data,
                filename=filename,
                content_type=mime,
                max_chars=MAX_EXTRACTED_ATTACHMENT_CHARS,
                max_pages=settings.document_max_pages,
                max_archive_bytes=settings.document_max_archive_bytes,
                ocr_languages=settings.document_ocr_languages,
                ocr_timeout_seconds=settings.document_ocr_timeout_seconds,
                ocr_dpi=settings.document_ocr_dpi,
            )
        except DocumentExtractionError as exc:
            logger.warning(
                "[chat] image text extraction skipped filename=%s code=%s",
                filename,
                exc.code,
            )
            transcripts[identity] = ""
        except Exception:
            logger.exception("[chat] image text extraction failed filename=%s", filename)
            transcripts[identity] = ""

    return transcripts


_TOOL_UNAVAILABLE_MESSAGES: dict[str, str] = {
    "searchWeb": "Web search is temporarily unavailable; the tutor will avoid unverified claims.",
    "evaluateCode": (
        "Code verification is temporarily unavailable; verify numerical steps carefully."
    ),
    "searchCurriculumNotes": "Could not search your uploaded notes right now.",
    "solveSymbolicMath": "Symbolic math verification failed for that expression.",
    "balanceChemicalEquation": "Chemical equation balancing tool could not verify that equation.",
    "searchWikipedia": "Wikipedia lookup was unavailable.",
    "convertUnits": "Unit conversion tool could not verify that unit.",
    "computeNumerical": "Numerical statistics tool was unavailable.",
}


def _sse_data(payload: dict) -> str:
    """Format a dict as a Vercel AI-SDK-compatible SSE data line."""
    return f"data: {json.dumps(payload)}\n\n"


def _sse_text_delta(text: str) -> str:
    return _sse_data({"type": "text-delta", "textDelta": text})


def _sse_message_id(message_id: str) -> str:
    return _sse_data({"type": "message-annotations", "annotations": [{"messageId": message_id}]})


def _sse_user_message_id(message_id: str) -> str:
    return _sse_data(
        {"type": "message-annotations", "annotations": [{"userMessageId": message_id}]}
    )


async def _stream_with_keepalives(
    stream: AsyncIterator[Any],
    interval_seconds: float = 15.0,
) -> AsyncIterator[Any | None]:
    """Yield provider chunks while sending periodic keepalives during quiet periods."""
    iterator = stream.__aiter__()
    pending = asyncio.ensure_future(iterator.__anext__())
    try:
        while True:
            completed, _ = await asyncio.wait({pending}, timeout=interval_seconds)
            if not completed:
                yield None
                continue
            try:
                chunk = pending.result()
            except StopAsyncIteration:
                return
            yield chunk
            pending = asyncio.ensure_future(iterator.__anext__())
    finally:
        if not pending.done():
            pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)


def _sse_thread_header(title: str) -> str:
    return _sse_data({"type": "message-annotations", "annotations": [{"threadTitle": title}]})


def _sse_error(message: str) -> str:
    return _sse_data({"type": "error", "error": message})


def _sse_activity(activity_id: str, label: str, status: str) -> str:
    """Emit a safe, user-facing activity state for the tutor timeline."""
    return _sse_data(
        {"type": "activity", "activityId": activity_id, "label": label, "status": status}
    )


def _sse_done() -> str:
    return "data: [DONE]\n\n"


_CITATION_ID_PATTERN = re.compile(r"\[((?:P|C|A|W)\d+)\]")


def _audit_citation_ids(
    answer: str,
    citation_records: Sequence[Mapping[str, object]],
) -> dict[str, list[str] | bool]:
    """Check that citation markers in an answer resolve to retrieved source IDs."""
    available = {
        str(record["citation_id"])
        for record in citation_records
        if isinstance(record.get("citation_id"), str)
    }
    cited = set(_CITATION_ID_PATTERN.findall(answer))
    return {
        "available_ids": sorted(available),
        "cited_ids": sorted(cited & available),
        "unknown_ids": sorted(cited - available),
        "uncited_ids": sorted(available - cited),
        "has_unknown_ids": bool(cited - available),
    }


async def _enqueue_thread_title(
    *,
    thread_id: uuid.UUID,
    user_id: uuid.UUID,
    message_id: uuid.UUID,
    prompt: str,
    model: str,
    repo: LearningRepository,
) -> str | None:
    """Queue title generation durably; return a deterministic fallback on queue failure."""
    from arq import create_pool
    from arq.connections import RedisSettings

    pool = None
    try:
        pool = await create_pool(
            RedisSettings.from_dsn(settings.arq_redis_url or settings.redis_url)
        )
        await pool.enqueue_job(
            "generate_thread_title_task",
            str(thread_id),
            str(user_id),
            prompt[:400],
            model,
            _job_id=f"thread-title-{thread_id}-{message_id}",
        )
        return None
    except Exception:
        logger.exception("Could not enqueue thread-title generation thread_id=%s", thread_id)
        return extract_fallback_title(prompt)
    finally:
        if pool is not None:
            await pool.aclose()


async def _stream_chat(
    *,
    principal: AuthenticatedPrincipal,
    thread_id: uuid.UUID,
    payload: SendMessageRequest,
    db: AsyncSession,
    redis: Redis | None = None,
) -> AsyncGenerator[str, None]:
    """
    Core streaming generator. Yields SSE-formatted strings.
    Handles pre-stream DB writes, LLM streaming, and post-stream persistence.
    """
    pipeline_started_at = time.perf_counter()
    repo = LearningRepository(db)

    # 1. Ownership check
    lookup_started_at = time.perf_counter()
    thread = await repo.get_thread(thread_id, principal.user_id)
    _log_chat_timing("thread_lookup", lookup_started_at)
    if thread is None:
        yield _sse_error("Thread not found.")
        yield _sse_done()
        return

    # 2. Determine model (whitelist-enforced)
    model = _resolve_chat_model(payload.model)

    # 3. Persist user message (pre-stream, best-effort on retry)
    user_persist_started_at = time.perf_counter()
    last_input = payload.messages[-1]
    typed_safety_assessment = SafetyService().assess(last_input.content)
    safety_assessment = typed_safety_assessment
    if last_input.role != "user":
        yield _sse_error("The final chat message must be a user message.")
        yield _sse_done()
        return

    user_message_id: str | None = None
    last_assistant_to_replace = None
    persisted_user_message = None
    if payload.is_retry:
        # A retry must repeat the exact newest persisted user turn. The browser
        # cannot replace an earlier turn by submitting a different transcript.
        persisted_user = await repo.get_last_user_message(thread_id)
        persisted_user_message = persisted_user
        requested_content = typed_safety_assessment.sanitized_text
        if (
            persisted_user is None
            or sanitize_user_input(persisted_user.content) != requested_content
        ):
            yield _sse_error("Retry must match the most recent persisted user message.")
            yield _sse_done()
            return
        last_stored = await repo.get_last_message(thread_id)
        if last_stored and last_stored.role == "assistant":
            last_assistant_to_replace = last_stored
    else:
        safe_content = typed_safety_assessment.sanitized_text
        resolved_attachments = _collect_chat_attachment_records([], payload)
        user_parts: list[dict[str, object]] | None = (
            [dict(entry) for entry in resolved_attachments] if resolved_attachments else None
        )
        user_message = await repo.insert_message(
            thread_id=thread_id,
            user_id=principal.user_id,
            role="user",
            content=safe_content,
            parts=user_parts,
        )
        user_message_id = str(user_message.id)
        persisted_user_message = user_message
    await db.commit()
    _log_chat_timing("user_message_persist", user_persist_started_at, retry=payload.is_retry)
    if user_message_id:
        yield _sse_user_message_id(user_message_id)

    audio_transcript_parts: list[dict[str, object]] = []
    image_transcript_parts: list[dict[str, object]] = []
    if typed_safety_assessment.action not in {"support", "block"}:
        try:
            attachment_messages = (
                await repo.list_recent_messages(thread_id, limit=100) if payload.is_retry else []
            )
            attachment_records = _collect_chat_attachment_records(attachment_messages, payload)
            existing_audio_transcripts = _collect_stored_chat_audio_transcripts(attachment_messages)
            existing_image_transcripts = _collect_stored_chat_image_transcripts(attachment_messages)
            raw_audio_transcripts = await _transcribe_chat_audio_attachments(
                attachment_records,
                principal.user_id,
                db,
                existing_audio_transcripts,
            )
            raw_image_transcripts = await _recognize_chat_image_attachments(
                attachment_records,
                principal.user_id,
                existing_image_transcripts,
            )
            safe_audio_texts: list[str] = []
            safe_image_texts: list[str] = []
            attachment_flagged = False
            attachment_records_by_identity = {
                record.get("file_id") or record.get("url") or "": record
                for record in attachment_records
            }
            for identity, transcript in raw_audio_transcripts.items():
                audio_assessment = (
                    SafetyService().assess(transcript) if transcript.strip() else None
                )
                safe_transcript = (
                    audio_assessment.sanitized_text.strip() if audio_assessment else ""
                )
                record = attachment_records_by_identity.get(identity, {})
                if identity not in existing_audio_transcripts:
                    audio_transcript_parts.append(
                        {
                            "type": "audio_transcript",
                            "file_id": record.get("file_id"),
                            "url": record.get("url"),
                            "filename": record.get("filename", "audio"),
                            "content_type": record.get("content_type"),
                            "text": safe_transcript,
                        }
                    )
                if audio_assessment:
                    safe_audio_texts.append(safe_transcript)
                    if audio_assessment.action in {"support", "block"}:
                        safety_assessment = audio_assessment
                        attachment_flagged = True
                        break

            if not attachment_flagged:
                for identity, transcript in raw_image_transcripts.items():
                    image_assessment = (
                        SafetyService().assess(transcript) if transcript.strip() else None
                    )
                    safe_transcript = (
                        image_assessment.sanitized_text.strip() if image_assessment else ""
                    )
                    record = attachment_records_by_identity.get(identity, {})
                    if identity not in existing_image_transcripts:
                        image_transcript_parts.append(
                            {
                                "type": "image_transcript",
                                "file_id": record.get("file_id"),
                                "url": record.get("url"),
                                "filename": record.get("filename", "image"),
                                "content_type": record.get("content_type"),
                                "text": safe_transcript,
                            }
                        )
                    if image_assessment:
                        safe_image_texts.append(safe_transcript)
                        if image_assessment.action in {"support", "block"}:
                            safety_assessment = image_assessment
                            attachment_flagged = True
                            break

            if not attachment_flagged and (safe_audio_texts or safe_image_texts):
                combined_text = "\n\n".join(
                    [
                        typed_safety_assessment.sanitized_text,
                        *safe_audio_texts,
                        *safe_image_texts,
                    ]
                )
                safety_assessment = SafetyService().assess(combined_text)
        except AppError as exc:
            yield _sse_error(exc.message)
            yield _sse_done()
            return
        except Exception:
            logger.exception("[chat] attachment transcription failed")
            yield _sse_error("Could not process an attachment. Please try another file.")
            yield _sse_done()
            return

    hidden_transcript_parts = audio_transcript_parts + image_transcript_parts
    if hidden_transcript_parts and persisted_user_message is not None:
        current_parts = list(persisted_user_message.parts or [])
        existing_part_ids = {
            (part.get("type"), part.get("file_id") or part.get("url"))
            for part in current_parts
            if isinstance(part, dict)
            and part.get("type") in {"audio_transcript", "image_transcript"}
        }
        current_parts.extend(
            part
            for part in hidden_transcript_parts
            if (part.get("type"), part.get("file_id") or part.get("url")) not in existing_part_ids
        )
        persisted_user_message.parts = current_parts
        await db.commit()

    if last_assistant_to_replace is not None:
        await repo.delete_message(last_assistant_to_replace.id)
        await db.commit()

    # Stop generation for clear high-risk content. Safety-related disclosures
    # also create a private teacher-review escalation with a generic reason.
    if safety_assessment.action in {"support", "block"}:
        if safety_assessment.escalation_required:
            try:
                from api.services.learning_service import LearningService

                await LearningService(db).create_escalation(
                    principal,
                    thread_id,
                    EscalationRequest(
                        reason="Safety-related conversation flagged for teacher review."
                    ),
                )
            except Exception:
                await db.rollback()
                logger.exception("[safety] Could not persist teacher-review escalation")
                yield _sse_error(
                    "Your message needs human support, but we could not safely save the review "
                    "request. Please try again shortly or contact a trusted adult directly."
                )
                yield _sse_done()
                return
        safe_response = safety_assessment.response or (
            "I can help with a safe, educational alternative."
        )
        await set_rls_service_context(db, "chat_completion")
        safety_message = await repo.insert_message(
            thread_id=thread_id,
            user_id=principal.user_id,
            role="assistant",
            content=safe_response,
            status="complete",
            usage={
                "provider": "gilaniai-safety",
                "model": "safety-service",
                "safety_category": safety_assessment.category,
            },
        )
        await db.commit()
        yield _sse_message_id(str(safety_message.id))
        yield _sse_text_delta(safe_response)
        yield _sse_done()
        return

    # 4. Pre-stream grounding & tools: Load profile, RAG notes, web search / code verification
    from api.ai.tools.grounding import (
        run_pre_stream_grounding,
        should_pre_run_code,
        should_pre_search_web,
    )

    identity_repo = IdentityRepository(db)
    knowledge_svc = KnowledgeService(db)
    last_user_text = safety_assessment.sanitized_text
    prompt_lower = last_user_text.lower()
    references_learning_context = bool(payload.attachment_url) or any(
        kw in prompt_lower
        for kw in (
            "note",
            "notes",
            "syllabus",
            "curriculum",
            "kcse",
            "cbc",
            "igcse",
            "my study",
            "study plan",
            "past paper",
        )
    )
    non_context_tool_query = (
        should_pre_search_web(last_user_text)
        or should_pre_run_code(last_user_text)
        or any(
            kw in prompt_lower
            for kw in (
                "python",
                "javascript",
                "typescript",
                "code",
                "function",
                "script",
                "algorithm",
                "debug",
                "search web",
                "search the web",
                "look up",
                "balance",
                "solve",
                "calculate",
                "compute",
                "derivative",
                "integral",
            )
        )
    )
    skip_study_context_ui = non_context_tool_query and not references_learning_context
    if not skip_study_context_ui:
        yield _sse_activity("context", "Preparing your study context…", "active")
    context_started_at = time.perf_counter()

    async def load_context():
        # AsyncSession is not safe for concurrent use; keep these queries sequential.
        profile = await identity_repo.get_profile(principal.user_id)
        has_notes = await knowledge_svc.has_user_notes(principal.user_id)
        if skip_study_context_ui and not has_notes:
            from api.services.knowledge_service import RAGContext

            return profile, has_notes, RAGContext.empty()
        rag_ctx = await knowledge_svc.retrieve_context(
            user_id=principal.user_id,
            query=last_user_text,
            curriculum=sanitize_curriculum(
                thread.curriculum or getattr(profile, "curriculum", None)
            ),
            subject=getattr(thread, "subject", None),
            level=profile.grade_level if profile else None,
        )
        return profile, has_notes, rag_ctx

    context_task = asyncio.create_task(load_context())
    try:
        while not context_task.done():
            completed, _ = await asyncio.wait({context_task}, timeout=15.0)
            if not completed:
                yield ": keepalive\n\n"
        profile, has_notes, rag_ctx = context_task.result()
        _log_chat_timing(
            "profile_and_rag_retrieval", context_started_at, citations=len(rag_ctx.citations)
        )
    except asyncio.CancelledError:
        context_task.cancel()
        await asyncio.gather(context_task, return_exceptions=True)
        raise
    except Exception:
        context_task.cancel()
        await asyncio.gather(context_task, return_exceptions=True)
        logger.exception("[chat] study-context retrieval failed")
        yield _sse_error("I couldn't prepare your study context. Please try again.")
        yield _sse_done()
        return

    if not skip_study_context_ui:
        yield _sse_activity("context", "Study context ready", "completed")
    student_name = profile.display_name if profile else None

    # Expose source metadata to the client and persist it with the assistant turn.
    rag_sources: list[dict[str, object]] = []
    for citation in rag_ctx.citations:
        source: dict[str, object] = {
            "id": citation.citation_id,
            "title": citation.title,
            "sourceType": citation.source_type,
            "sourceId": str(citation.source_id),
            "chunkId": str(citation.chunk_id),
            "chunkIndex": citation.chunk_index,
            "score": round(citation.score, 4),
            "curriculum": citation.curriculum,
            "subject": citation.subject,
            "level": citation.level,
            "resourceType": citation.resource_type,
            "sourceClass": citation.source_class,
            "academicYear": citation.academic_year,
            "jurisdiction": citation.jurisdiction,
            "awardingBody": citation.awarding_body,
            "qualification": citation.qualification,
            "pathway": citation.pathway,
            "assessmentType": citation.assessment_type,
            "learningOutcome": citation.learning_outcome,
            "syllabusEdition": citation.syllabus_edition,
            "effectiveDate": citation.effective_date,
            "language": citation.language,
            "pageNumbers": citation.page_numbers,
            "attribution": citation.source_attribution,
            "license": citation.license_name,
        }
        if citation.source_url:
            source["url"] = citation.source_url
        if citation.license_url:
            source["licenseUrl"] = citation.license_url
        rag_sources.append(source)
    if rag_sources:
        yield _sse_data(
            {
                "type": "message-annotations",
                "annotations": [{"sources": rag_sources}],
            }
        )

    pre_search_id: str | None = None
    if should_pre_search_web(last_user_text):
        pre_search_id = f"pre_search_{uuid.uuid4().hex[:8]}"
        yield _sse_data(
            {
                "type": "tool-call",
                "toolCallId": pre_search_id,
                "toolName": "searchWeb",
            }
        )
    pre_code_id: str | None = None
    if should_pre_run_code(last_user_text):
        pre_code_id = f"pre_code_{uuid.uuid4().hex[:8]}"
        yield _sse_data(
            {
                "type": "tool-call",
                "toolCallId": pre_code_id,
                "toolName": "evaluateCode",
            }
        )

    # Proactively run pre-stream tools (web search, sandboxed code calculation) before first token
    grounding_started_at = time.perf_counter()
    grounding_task = asyncio.create_task(
        run_pre_stream_grounding(
            user_prompt=last_user_text,
            user_id=principal.user_id,
            attachment_url=payload.attachment_url,
            rag_context=rag_ctx.formatted if rag_ctx else "",
        )
    )
    try:
        while not grounding_task.done():
            completed, _ = await asyncio.wait({grounding_task}, timeout=15.0)
            if not completed:
                yield ": keepalive\n\n"
        grounding = grounding_task.result()
        _log_chat_timing("pre_stream_tools", grounding_started_at, sources=len(grounding.sources))
    except asyncio.CancelledError:
        grounding_task.cancel()
        await asyncio.gather(grounding_task, return_exceptions=True)
        raise
    except Exception:
        grounding_task.cancel()
        await asyncio.gather(grounding_task, return_exceptions=True)
        logger.exception("[chat] pre-stream grounding failed")
        yield _sse_error("I couldn't verify the study context. Please try again.")
        yield _sse_done()
        return
    if pre_search_id is not None:
        yield _sse_data(
            {
                "type": "tool-result",
                "toolCallId": pre_search_id,
                "toolName": "searchWeb",
                "ok": bool(grounding.sources),
            }
        )
    if pre_code_id is not None:
        yield _sse_data(
            {
                "type": "tool-result",
                "toolCallId": pre_code_id,
                "toolName": "evaluateCode",
                "ok": bool(grounding.code_execution),
            }
        )
    grounded_context = grounding.formatted_context()

    # Normalize web citations so they have stable IDs and survive history reloads.
    web_citations: list[dict[str, str]] = []
    for web_source in grounding.sources:
        url_value = web_source.get("url")
        if not isinstance(url_value, str) or not url_value.startswith(("https://", "http://")):
            continue
        title_value = web_source.get("title")
        web_citations.append(
            {
                "citation_id": f"W{len(web_citations) + 1}",
                "source_type": "public_web_source",
                "title": (title_value if isinstance(title_value, str) else "Verified web source"),
                "source_url": url_value,
            }
        )
    if web_citations:
        yield _sse_data(
            {
                "type": "message-annotations",
                "annotations": [
                    {
                        "sources": [
                            {
                                "id": item["citation_id"],
                                "title": item["title"],
                                "sourceType": item["source_type"],
                                "url": item["source_url"],
                            }
                            for item in web_citations
                        ]
                    }
                ],
            }
        )

    # The database is the sole authority for conversation history. Client-supplied
    # assistant/system/tool messages are deliberately ignored to prevent transcript
    # forgery and prompt-boundary manipulation.
    stored_messages = await repo.list_recent_messages(thread_id, limit=100)
    history: list[ChatMessage] = []
    for stored in stored_messages:
        if stored.role not in {"user", "assistant"} or stored.status not in (None, "complete"):
            continue
        content = stored.content
        if stored.role == "user":
            transcript_blocks = []
            for part in getattr(stored, "parts", None) or []:
                if not isinstance(part, dict):
                    continue
                part_type = part.get("type")
                if part_type not in {"audio_transcript", "image_transcript"}:
                    continue
                is_audio = part_type == "audio_transcript"
                empty_label = "[No speech detected]" if is_audio else "[No readable text detected]"
                transcript = str(part.get("text") or "").strip() or empty_label
                safe_name = escape(str(part.get("filename") or "attachment"), quote=True)
                tag = "attached_audio_transcript" if is_audio else "attached_image_transcript"
                transcript_blocks.append(
                    f'<{tag} name="{safe_name}">\n{escape(transcript)}\n</{tag}>'
                )
            if transcript_blocks:
                content = content + "\n\n" + "\n\n".join(transcript_blocks)
        history.append(ChatMessage(role=stored.role, content=content))

    effective_att_urls = _collect_chat_attachment_records(stored_messages, payload)

    if effective_att_urls and history and history[-1].role == "user":
        inline_parts: list[dict[str, object]] = []
        text_blocks: list[str] = []
        for attachment_ref in effective_att_urls:
            if (attachment_ref.get("content_type") or "").startswith("audio/"):
                continue
            _att_name = attachment_ref.get("filename", "attachment")
            _safe_att_name = escape(_att_name, quote=True)
            try:
                file_id = attachment_ref.get("file_id")
                if file_id:
                    from api.storage.factory import get_storage_adapter

                    try:
                        parsed_file_id = uuid.UUID(file_id)
                    except ValueError as exc:
                        raise UnprocessableEntityError("Invalid attachment reference.") from exc
                    storage_key = f"chat-attachments/{principal.user_id}/{parsed_file_id}"
                    data = await get_storage_adapter().get_object(key=storage_key)
                    mime = attachment_ref.get("content_type", "application/octet-stream")
                    _validate_stored_attachment(data, mime)
                else:
                    data, mime = await fetch_attachment(
                        attachment_ref.get("url", ""), principal.user_id
                    )
            except (UnprocessableEntityError, PayloadTooLargeError) as exc:
                yield _sse_error(exc.message)
                yield _sse_done()
                return
            except Exception:
                logger.exception("Could not read chat attachment user_id=%s", principal.user_id)
                yield _sse_error(f"Could not retrieve '{_safe_att_name}'. Please upload it again.")
                yield _sse_done()
                return
            if mime.startswith("image/") or mime == "application/pdf":
                inline_parts.append({"type": "inline_data", "mime_type": mime, "data": data})
            elif mime in ("text/plain", "text/markdown"):
                decoded = data.decode("utf-8-sig", errors="replace")[
                    :MAX_EXTRACTED_ATTACHMENT_CHARS
                ]
                text_blocks.append(
                    f'<attached_file name="{_safe_att_name}">\n{decoded}\n</attached_file>'
                )
            elif mime in ("text/csv", "text/tab-separated-values"):
                decoded = _extract_csv_text(
                    data, delimiter="\t" if mime == "text/tab-separated-values" else ","
                )
                text_blocks.append(
                    f'<attached_file name="{_safe_att_name}">\n{decoded}\n</attached_file>'
                )
            elif mime == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
                decoded = await asyncio.to_thread(_extract_docx_text, data)
                if decoded:
                    text_blocks.append(
                        f'<attached_file name="{_safe_att_name}">\n{decoded}\n</attached_file>'
                    )
                else:
                    yield _sse_error(
                        f"Could not extract readable text from '{_safe_att_name}'. "
                        "If it contains scanned images, please save it as a PDF or attach images."
                    )
                    yield _sse_done()
                    return
            elif mime == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet":
                decoded = _extract_xlsx_text(data)
                if decoded:
                    text_blocks.append(
                        f'<attached_file name="{_safe_att_name}">\n{decoded}\n</attached_file>'
                    )
                else:
                    yield _sse_error(
                        f"Could not extract spreadsheet cells from '{_safe_att_name}'."
                    )
                    yield _sse_done()
                    return
            elif mime == "application/vnd.oasis.opendocument.spreadsheet":
                decoded = _extract_ods_text(data)
                if decoded:
                    text_blocks.append(
                        f'<attached_file name="{_safe_att_name}">\n{decoded}\n</attached_file>'
                    )
                else:
                    yield _sse_error(
                        f"Could not extract spreadsheet cells from '{_safe_att_name}'."
                    )
                    yield _sse_done()
                    return

        last = history[-1]
        next_content = last.content + ("\n\n" + "\n\n".join(text_blocks) if text_blocks else "")
        history[-1] = ChatMessage(
            role=last.role,
            content=next_content,
            parts=inline_parts,
        )

    profile_curr = getattr(profile, "curriculum", None)
    profile_grade = getattr(profile, "grade_level", None)
    effective_curriculum = thread.curriculum or (
        profile_curr if isinstance(profile_curr, str) else None
    )
    effective_grade_level = profile_grade if isinstance(profile_grade, str) else None
    try:
        user_settings = await identity_repo.get_or_create_settings(principal.user_id)
        tutor_tone = (
            user_settings.tutor_tone
            if isinstance(getattr(user_settings, "tutor_tone", None), str)
            else "encouraging"
        )
        tutor_style = (
            user_settings.tutor_style
            if isinstance(getattr(user_settings, "tutor_style", None), str)
            else "socratic"
        )
        tutor_depth = (
            user_settings.tutor_depth
            if isinstance(getattr(user_settings, "tutor_depth", None), str)
            else "standard"
        )
    except Exception:
        tutor_tone = "encouraging"
        tutor_style = "socratic"
        tutor_depth = "standard"

    prompt_build_started_at = time.perf_counter()
    final_messages = build_chat_messages(
        history,
        student_name=student_name,
        curriculum=effective_curriculum,
        grade_level=effective_grade_level,
        tutor_tone=tutor_tone,
        tutor_style=tutor_style,
        tutor_depth=tutor_depth,
        notes_context=grounded_context,
    )
    _log_chat_timing("prompt_build", prompt_build_started_at, message_count=len(final_messages))

    # Release the read transaction/pooled connection before waiting on the LLM.
    await db.commit()

    # 5. Stream from LLM provider within chat bulkhead guard (with multi-step tools)
    from api.ai.tools.tutor_tools import build_tutor_tools
    from api.core.bulkhead import chat_bulkhead

    tutor_tools = build_tutor_tools(
        user_id=principal.user_id,
        knowledge_svc=knowledge_svc,
        has_notes=has_notes,
        curriculum=sanitize_curriculum(thread.curriculum or getattr(profile, "curriculum", None)),
        subject=getattr(thread, "subject", None),
        level=profile.grade_level if profile else None,
    )
    full_text = ""
    total_tokens = 0
    usage_metrics: dict[str, int] = {}
    operation_id = uuid.uuid4()
    credit_reservation = None
    provider_call_records: list[dict[str, Any]] = []
    provider_call_index = 0
    provider_call_started_at = time.perf_counter()
    provider_call_completed = False
    provider_call_started = False
    active_step: int | None = None
    final_finish_reason = "stop"
    continuation_count = 0
    seen_source_urls = {s.get("url", "") for s in grounding.sources}

    # Create the assistant row before generation so the browser can identify it
    # immediately and interrupted output can be recovered from the database.
    await set_rls_service_context(db, "chat_completion")
    assistant_msg = await repo.insert_message(
        thread_id=thread_id,
        user_id=principal.user_id,
        role="assistant",
        content="",
        status="streaming",
    )
    assistant_msg_id = assistant_msg.id
    await db.commit()
    last_checkpoint_length = 0
    provider = None
    llm_started_at = time.perf_counter()
    first_token_logged = False

    async def persist_provider_usage(*, status: str, error_code: str | None = None) -> None:
        if provider is None or not provider_call_started:
            return
        from api.services.ai_usage_service import AIUsageService

        provider_key = getattr(provider, "provider_name", None)
        if not isinstance(provider_key, str):
            provider_key = settings.llm_provider
        resolved_model = getattr(provider, "resolved_model", None)
        if not isinstance(resolved_model, str) or not resolved_model:
            resolved_model = model
        calls = provider_call_records or [
            {
                "provider_call_index": 0,
                "provider_key": provider_key,
                "model_key": resolved_model,
                "raw_usage": None,
                "fallback_total_tokens": 0,
                "latency_ms": None,
                "status": status,
            }
        ]
        from api.db.session import set_rls_user_context

        await set_rls_user_context(db, principal.user_id)
        usage_service = AIUsageService(db)
        for call in calls:
            await usage_service.record_provider_call(
                operation_id=operation_id,
                provider_call_index=call["provider_call_index"],
                user_id=principal.user_id,
                assistant_message_id=assistant_msg_id,
                request_id=call.get("request_id") or request_id_ctx.get() or None,
                task_type="chat",
                provider_key=call["provider_key"],
                model_key=call["model_key"],
                raw_usage=call.get("raw_usage"),
                fallback_total_tokens=call.get("fallback_total_tokens", 0),
                status=call.get("status", status),
                latency_ms=call.get("latency_ms"),
                error_code=call.get("error_code") or error_code,
                routing_policy_version=getattr(provider, "routing_policy_version", None),
            )

    def capture_fallback_attempts() -> bool:
        nonlocal provider_call_index
        attempts = getattr(provider, "attempt_records", None)
        if not isinstance(attempts, list) or not attempts:
            return False
        for attempt in attempts:
            provider_call_records.append(
                {
                    **attempt,
                    "provider_call_index": provider_call_index,
                    "request_id": request_id_ctx.get() or None,
                }
            )
            provider_call_index += 1
        return True

    try:
        from api.services.ai_credit_billing_service import AICreditBillingService

        provider = await get_task_llm_provider(
            db,
            task_type="chat",
            user_id=principal.user_id,
            redis_client=redis,
            preferred_model=model,
        )
        selected_provider = getattr(provider, "provider_name", None) or settings.llm_provider
        selected_model = getattr(provider, "resolved_model", None) or model
        provider_models = get_provider_models(provider, model, selected_provider)
        credit_reservation = await AICreditBillingService(db).reserve(
            user_id=principal.user_id,
            operation_id=operation_id,
            task_type="chat",
            provider_key=selected_provider,
            model_key=selected_model,
            provider_models=provider_models,
            prompt_text=(
                SYSTEM_PROMPT
                + "\n"
                + "\n".join(str(getattr(message, "content", message)) for message in final_messages)
                + "\n"
                + str(tutor_tools)
            ),
            max_tool_steps=8,
        )
        if credit_reservation is not None:
            yield _sse_data(
                {
                    "type": "billing-estimate",
                    "estimatedCredits": credit_reservation.reserved_credits,
                    "includedCredits": credit_reservation.included_credits,
                    "purchasedCredits": credit_reservation.purchased_credits,
                    "maxOperationCredits": credit_reservation.max_operation_credits,
                }
            )
        yield _sse_message_id(str(assistant_msg.id))
        yield _sse_activity("thinking", "Thinking…", "active")
        provider_call_started = True
        provider_call_started_at = time.perf_counter()
        provider_call_completed = False
        async with chat_bulkhead.acquire():
            async for chunk in _stream_with_keepalives(
                provider.stream(
                    final_messages,
                    model=model,
                    system_prompt=SYSTEM_PROMPT,
                    temperature=0.2,
                    max_steps=8,
                    tools=tutor_tools,
                )
            ):
                if chunk is None:
                    yield ": keepalive\n\n"
                    continue
                if chunk.step is not None and chunk.step != active_step:
                    active_step = chunk.step
                    yield _sse_data({"type": "step-start", "step": active_step})
                if chunk.text:
                    if not first_token_logged:
                        _log_chat_timing("first_token_from_request", pipeline_started_at)
                        _log_chat_timing("first_token_from_llm_start", llm_started_at)
                        first_token_logged = True
                    full_text += chunk.text
                    if len(full_text) - last_checkpoint_length >= 1200:
                        await set_rls_service_context(db, "chat_completion")
                        await repo.update_message_state(
                            assistant_msg, content=full_text, status="streaming"
                        )
                        await db.commit()
                        last_checkpoint_length = len(full_text)
                    yield _sse_text_delta(chunk.text)
                for tc in chunk.tool_calls:
                    yield _sse_data(
                        {
                            "type": "tool-call",
                            "toolCallId": tc.get("toolCallId"),
                            "toolName": tc.get("toolName"),
                        }
                    )
                for tr in chunk.tool_results:
                    tool_name = str(tr.get("toolName") or "")
                    result_obj = tr.get("result")
                    has_error = isinstance(result_obj, dict) and bool(result_obj.get("error"))
                    yield _sse_data(
                        {
                            "type": "tool-result",
                            "toolCallId": tr.get("toolCallId"),
                            "toolName": tool_name,
                            "ok": not has_error,
                        }
                    )
                    if has_error:
                        err_detail = (
                            result_obj.get("error") if isinstance(result_obj, dict) else "unknown"
                        )
                        logger.warning(
                            "[chat] tool_unavailable tool=%s error=%s",
                            tool_name or "unknown",
                            err_detail,
                        )
                        fallback_msg = (
                            f"Verification tool '{tool_name or 'unknown'}' was unavailable."
                        )
                        yield _sse_data(
                            {
                                "type": "tool-status",
                                "toolName": tool_name,
                                "status": "unavailable",
                                "message": _TOOL_UNAVAILABLE_MESSAGES.get(
                                    tool_name,
                                    fallback_msg,
                                ),
                            }
                        )
                    elif tool_name == "searchWeb" and isinstance(result_obj, dict):
                        new_sources = [
                            s
                            for s in result_obj.get("sources", [])
                            if isinstance(s, dict)
                            and s.get("url")
                            and s["url"] not in seen_source_urls
                        ]
                        if new_sources:
                            seen_source_urls.update(s["url"] for s in new_sources)
                            added_citations: list[dict[str, str]] = []
                            for source in new_sources:
                                url = str(source["url"])
                                if not url.startswith(("https://", "http://")):
                                    continue
                                citation = {
                                    "citation_id": f"W{len(web_citations) + 1}",
                                    "source_type": "public_web_source",
                                    "title": str(source.get("title") or "Verified web source"),
                                    "source_url": url,
                                }
                                web_citations.append(citation)
                                added_citations.append(citation)
                            if added_citations:
                                yield _sse_data(
                                    {
                                        "type": "message-annotations",
                                        "annotations": [
                                            {
                                                "sources": [
                                                    {
                                                        "id": item["citation_id"],
                                                        "title": item["title"],
                                                        "sourceType": item["source_type"],
                                                        "url": item["source_url"],
                                                    }
                                                    for item in added_citations
                                                ]
                                            }
                                        ],
                                    }
                                )
                if chunk.tool_results and chunk.step is not None:
                    yield _sse_data(
                        {
                            "type": "step-finish",
                            "step": chunk.step,
                            "finishReason": chunk.finish_reason or "tool_calls",
                        }
                    )
                    active_step = None
                if chunk.is_final:
                    if not callable(getattr(provider, "get_provider_models", None)):
                        call_provider = getattr(provider, "provider_name", None)
                        if not isinstance(call_provider, str):
                            call_provider = settings.llm_provider
                        call_model = getattr(provider, "resolved_model", None)
                        if not isinstance(call_model, str) or not call_model:
                            call_model = model
                        provider_call_records.append(
                            {
                                "provider_call_index": provider_call_index,
                                "provider_key": call_provider,
                                "model_key": call_model,
                                "raw_usage": dict(chunk.usage),
                                "fallback_total_tokens": chunk.total_tokens,
                                "status": "completed",
                                "latency_ms": int(
                                    (time.perf_counter() - provider_call_started_at) * 1000
                                ),
                                "finish_reason": chunk.finish_reason or "stop",
                                "request_id": request_id_ctx.get() or None,
                            }
                        )
                        provider_call_index += 1
                        provider_call_completed = True
                    total_tokens = chunk.total_tokens
                    for metric, value in chunk.usage.items():
                        usage_metrics[metric] = usage_metrics.get(metric, 0) + int(value)
                    final_finish_reason = chunk.finish_reason or "stop"
                    if final_finish_reason != "max_tokens" and active_step is not None:
                        yield _sse_data(
                            {
                                "type": "step-finish",
                                "step": active_step,
                                "finishReason": final_finish_reason,
                            }
                        )
                        active_step = None

            if callable(getattr(provider, "get_provider_models", None)):
                if capture_fallback_attempts():
                    provider_call_completed = True

            # Auto-continue if the model hit max_tokens mid-sentence or mid-formula
            for _cont_attempt in range(2):
                if final_finish_reason != "max_tokens" or not full_text.strip():
                    break
                continuation_count += 1
                cont_messages = [
                    *final_messages,
                    ChatMessage(role="assistant", content=full_text),
                    ChatMessage(
                        role="user",
                        content=(
                            "Continue seamlessly from the exact point where your previous "
                            "response stopped. Do not repeat any earlier text, headings, or "
                            "steps. Complete any unfinished sentence, derivation, or formula."
                        ),
                    ),
                ]
                provider_call_started = True
                provider_call_started_at = time.perf_counter()
                provider_call_completed = False
                async for cont_chunk in _stream_with_keepalives(
                    provider.stream(
                        cont_messages,
                        model=model,
                        system_prompt=SYSTEM_PROMPT,
                        temperature=0.2,
                        max_steps=1,
                        tools=None,
                    )
                ):
                    if cont_chunk is None:
                        yield ": keepalive\n\n"
                        continue
                    if cont_chunk.text:
                        full_text += cont_chunk.text
                        if len(full_text) - last_checkpoint_length >= 1200:
                            await set_rls_service_context(db, "chat_completion")
                            await repo.update_message_state(
                                assistant_msg, content=full_text, status="streaming"
                            )
                            await db.commit()
                            last_checkpoint_length = len(full_text)
                        yield _sse_text_delta(cont_chunk.text)
                    if cont_chunk.is_final:
                        if not callable(getattr(provider, "get_provider_models", None)):
                            call_provider = getattr(provider, "provider_name", None)
                            if not isinstance(call_provider, str):
                                call_provider = settings.llm_provider
                            call_model = getattr(provider, "resolved_model", None)
                            if not isinstance(call_model, str) or not call_model:
                                call_model = model
                            provider_call_records.append(
                                {
                                    "provider_call_index": provider_call_index,
                                    "provider_key": call_provider,
                                    "model_key": call_model,
                                    "raw_usage": dict(cont_chunk.usage),
                                    "fallback_total_tokens": cont_chunk.total_tokens,
                                    "status": "completed",
                                    "latency_ms": int(
                                        (time.perf_counter() - provider_call_started_at) * 1000
                                    ),
                                    "finish_reason": cont_chunk.finish_reason or "stop",
                                    "request_id": request_id_ctx.get() or None,
                                }
                            )
                            provider_call_index += 1
                            provider_call_completed = True
                        total_tokens += cont_chunk.total_tokens
                        for metric, value in cont_chunk.usage.items():
                            usage_metrics[metric] = usage_metrics.get(metric, 0) + int(value)
                        final_finish_reason = cont_chunk.finish_reason or "stop"

                if callable(getattr(provider, "get_provider_models", None)):
                    if capture_fallback_attempts():
                        provider_call_completed = True

            if active_step is not None:
                yield _sse_data(
                    {
                        "type": "step-finish",
                        "step": active_step,
                        "finishReason": final_finish_reason,
                    }
                )
                active_step = None
        _log_chat_timing("llm_generation", llm_started_at, first_token_seen=first_token_logged)
    except (asyncio.CancelledError, GeneratorExit):
        # The client disconnected. Preserve everything generated so far.
        try:
            repo.evict_message(assistant_msg.id)
            await db.rollback()
            if (
                provider is not None
                and provider_call_started
                and not provider_call_completed
                and not capture_fallback_attempts()
            ):
                call_provider = getattr(provider, "provider_name", None)
                if not isinstance(call_provider, str):
                    call_provider = settings.llm_provider
                call_model = getattr(provider, "resolved_model", None)
                if not isinstance(call_model, str) or not call_model:
                    call_model = model
                provider_call_records.append(
                    {
                        "provider_call_index": provider_call_index,
                        "provider_key": call_provider,
                        "model_key": call_model,
                        "raw_usage": None,
                        "status": "interrupted",
                        "latency_ms": int((time.perf_counter() - provider_call_started_at) * 1000),
                        "finish_reason": "cancelled",
                        "request_id": request_id_ctx.get() or None,
                    }
                )
            await set_rls_service_context(db, "chat_completion")
            await repo.update_message_state(
                assistant_msg,
                content=full_text,
                status="interrupted" if full_text.strip() else "failed",
                usage={
                    "model": model,
                    "provider": (
                        getattr(provider, "provider_name", None)
                        if isinstance(getattr(provider, "provider_name", None), str)
                        else settings.llm_provider
                    ),
                    "finish_reason": "cancelled",
                },
            )
            await persist_provider_usage(status="interrupted", error_code="client_disconnected")
            await db.commit()
            if credit_reservation is not None:
                from api.services.ai_credit_billing_service import AICreditBillingService

                billing = AICreditBillingService(db)
                if not provider_call_started:
                    await billing.release(
                        user_id=principal.user_id,
                        operation_id=operation_id,
                    )
                else:
                    await billing.settle_from_usage(
                        user_id=principal.user_id,
                        operation_id=operation_id,
                    )
            if not full_text.strip() and not provider_call_completed:
                await RateLimiterService(redis).refund(principal.user_id, "messages")
        except Exception:
            logger.exception("[chat] Could not persist cancelled partial response")
        raise
    except Exception as exc:
        try:
            repo.evict_message(assistant_msg.id)
            await db.rollback()
            provider_name = getattr(provider, "provider_name", None)
            if not isinstance(provider_name, str):
                provider_name = settings.llm_provider
            if provider is not None and not provider_call_completed:
                call_model = getattr(provider, "resolved_model", None)
                if not isinstance(call_model, str) or not call_model:
                    call_model = model
                provider_call_records.append(
                    {
                        "provider_call_index": provider_call_index,
                        "provider_key": provider_name,
                        "model_key": call_model,
                        "raw_usage": None,
                        "status": "failed",
                        "latency_ms": int((time.perf_counter() - provider_call_started_at) * 1000),
                        "finish_reason": "error",
                        "error_code": getattr(exc, "code", "AI_PROVIDER_ERROR"),
                        "request_id": request_id_ctx.get() or None,
                    }
                )
            await set_rls_service_context(db, "chat_completion")
            await repo.update_message_state(
                assistant_msg,
                content=full_text,
                status="interrupted" if full_text.strip() else "failed",
                usage={
                    "model": model,
                    "provider": provider_name,
                    "finish_reason": "error",
                },
            )
            await persist_provider_usage(status="failed", error_code="provider_error")
            await db.commit()
            if credit_reservation is not None:
                from api.services.ai_credit_billing_service import AICreditBillingService

                billing = AICreditBillingService(db)
                if provider is None:
                    await billing.release(
                        user_id=principal.user_id,
                        operation_id=operation_id,
                    )
                else:
                    await billing.settle_from_usage(
                        user_id=principal.user_id,
                        operation_id=operation_id,
                    )
            if not full_text.strip() and not provider_call_completed:
                await RateLimiterService(redis).refund(principal.user_id, "messages")
        except Exception:
            logger.exception("[chat] Could not persist failed partial response")
        err_msg = str(exc)
        if isinstance(exc, AppError) and exc.code in {
            "INSUFFICIENT_AI_CREDITS",
            "AI_BILLING_REVIEW_REQUIRED",
            "AI_BILLING_NOT_CONFIGURED",
            "AI_AUDIO_BILLING_NOT_CONFIGURED",
            "AI_OPERATION_LIMIT",
            "AI_PLAN_UNAVAILABLE",
        }:
            yield _sse_error(exc.message)
        elif isinstance(exc, AppError) and exc.code in {
            "UNSUPPORTED_ATTACHMENT_TYPE",
            "INVALID_ATTACHMENT_DATA",
            "ATTACHMENT_PROCESSING_UNAVAILABLE",
            "ATTACHMENT_PROCESSING_FAILED",
            "PDF_TEXT_NOT_AVAILABLE",
            "DOCUMENT_OCR_UNAVAILABLE",
            "DOCUMENT_OCR_TIMEOUT",
            "DOCUMENT_OCR_FAILED",
            "DOCUMENT_OCR_PAGE_LIMIT",
            "DOCUMENT_EXTRACTION_UNAVAILABLE",
            "DOCUMENT_EXTRACTION_FAILED",
        }:
            yield _sse_error(exc.message)
        elif "429" in err_msg or "rate" in err_msg.lower() or "quota" in err_msg.lower():
            yield _sse_error("The AI tutor is temporarily over capacity. Please try again shortly.")
        else:
            yield _sse_error("GilaniAI couldn't generate a response right now. Please try again.")
        yield _sse_done()
        return

    # 6. Persist assistant message + AuditLog (post-stream, best-effort)
    safe_response = (
        full_text.strip() or "Sorry, I couldn't generate a response right now. Please try again."
    )
    actual_provider = getattr(provider, "provider_name", None)
    if not isinstance(actual_provider, str):
        actual_provider = settings.llm_provider
    actual_model = getattr(provider, "resolved_model", None)
    if not isinstance(actual_model, str) or not actual_model:
        actual_model = model
    prompt_tokens = usage_metrics.get("prompt_token_count", 0)
    cached_tokens = usage_metrics.get("cached_content_token_count", 0)
    cache_hit_ratio = cached_tokens / prompt_tokens if prompt_tokens else 0.0
    citation_records = [
        *[citation.model_dump(mode="json") for citation in rag_ctx.citations],
        *web_citations,
    ]
    citation_audit = _audit_citation_ids(safe_response, citation_records)
    usage_record = {
        "total_tokens": total_tokens,
        "model": actual_model,
        "provider": actual_provider,
        "prompt_version": PROMPT_VERSION,
        "citations": citation_records,
        "citation_audit": citation_audit,
        **usage_metrics,
    }
    persistence_started_at = time.perf_counter()
    try:
        await set_rls_service_context(db, "chat_completion")
        msg = await repo.update_message_state(
            assistant_msg,
            content=safe_response,
            status="complete",
            usage=usage_record,
        )
        if msg is None:
            raise RuntimeError("Assistant message disappeared before completion could be saved.")
        await persist_provider_usage(status="completed")
        db.add(
            AuditLog(
                id=uuid.uuid4(),
                actor_id=principal.user_id,
                action="tutor.message",
                subject_id=thread_id,
                request_id=request_id_ctx.get() or None,
                metadata_={
                    "thread_id": str(thread_id),
                    "model": actual_model,
                    "total_tokens": total_tokens,
                    "provider": actual_provider,
                    "prompt_version": PROMPT_VERSION,
                    **usage_metrics,
                    "cached_token_ratio": round(cache_hit_ratio, 4),
                    "response_length": len(safe_response),
                    "finish_reason": final_finish_reason,
                    "continuation_count": continuation_count,
                    "citation_audit": citation_audit,
                },
                created_at=datetime.now(UTC),
            )
        )
        await db.commit()
        if credit_reservation is not None:
            from api.services.ai_credit_billing_service import AICreditBillingService

            await AICreditBillingService(db).settle_from_usage(
                user_id=principal.user_id,
                operation_id=operation_id,
            )
        _log_chat_timing(
            "assistant_persist_and_audit",
            persistence_started_at,
            response_chars=len(safe_response),
        )
        # The message ID was sent before generation so interrupted turns remain addressable.
        yield _sse_data(
            {
                "type": "message-annotations",
                "annotations": [{"citationAudit": citation_audit}],
            }
        )

        # 7. Queue title generation only on the first user message of a thread
        # whose title is still generic. Subsequent messages on the same thread
        # keep the existing title.
        is_first_user_message = sum(1 for item in history if item.role == "user") <= 1
        normalized_title = (thread.title or "").strip().lower()
        if is_first_user_message and normalized_title in {
            "",
            "new chat",
            "untitled",
            "study session",
            "new study session",
        }:
            fallback_title = await _enqueue_thread_title(
                thread_id=thread_id,
                user_id=principal.user_id,
                message_id=msg.id,
                prompt=last_user_text,
                model=actual_model,
                repo=repo,
            )
            if fallback_title:
                await repo.update_thread_title(thread_id, principal.user_id, fallback_title)
                await db.commit()
                yield _sse_thread_header(fallback_title)
    except Exception as persist_exc:
        # Stream already delivered — log and still settle/release any credit reservation.
        import logging

        logging.getLogger(__name__).error("[chat] persist_failed: %s", persist_exc, exc_info=True)
        try:
            await db.rollback()
            if credit_reservation is not None:
                from api.services.ai_credit_billing_service import AICreditBillingService

                await persist_provider_usage(status="completed")
                await db.commit()
                await AICreditBillingService(db).settle_from_usage(
                    user_id=principal.user_id,
                    operation_id=operation_id,
                )
        except Exception:
            logger.exception("[chat] fallback settlement after persist_failed also failed")

    yield _sse_done()


@router.post(
    "/chat/{thread_id}/message",
    summary="Stream a chat message response (SSE)",
    response_description="text/event-stream — Vercel AI SDK compatible",
    status_code=200,
)
async def send_message(
    thread_id: uuid.UUID,
    payload: SendMessageRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
    redis: Redis | None = Depends(get_redis),
) -> StreamingResponse:
    """
    Send a chat message and receive the AI tutor response as a Server-Sent Events stream.

    The SSE wire format is compatible with the Vercel AI SDK `useChat()` hook:
    - Each chunk: `data: {"type": "text-delta", "textDelta": "..."}\n\n`
    - Final frame: `data: [DONE]\n\n`

    Authentication: Bearer token required.
    Ownership: thread_id must belong to the authenticated user.
    """
    if redis is None:
        raise ServiceUnavailableError("Chat is temporarily unavailable. Please try again.")

    lock = redis.lock(
        f"gilani:chat:thread:{principal.user_id}:{thread_id}",
        timeout=_CHAT_LOCK_TTL_SECONDS,
        blocking_timeout=0,
    )
    try:
        acquired = await lock.acquire(blocking=False)
    except Exception as exc:
        logger.exception("[chat] failed to acquire conversation lock")
        raise ServiceUnavailableError("Chat is temporarily unavailable. Please try again.") from exc
    if not acquired:
        raise ConflictError(
            "A response is already being generated in this conversation. "
            "Wait for it to finish or stop it before sending another message."
        )

    quota_started_at = time.perf_counter()
    try:
        plan_key = await resolve_user_plan_key(db, principal.user_id)
        await RateLimiterService(redis).check_and_consume(
            principal.user_id,
            "messages",
            plan_key=plan_key,
        )
        _log_chat_timing("quota_check", quota_started_at, plan=plan_key)
    except Exception:
        try:
            owned_result = lock.owned()
            if await owned_result if inspect.isawaitable(owned_result) else owned_result:
                await lock.release()
        except Exception:
            logger.exception("[chat] failed to release conversation lock after rejection")
        raise

    lock_lost = asyncio.Event()

    async def renew_lock() -> None:
        while True:
            await asyncio.sleep(_CHAT_LOCK_RENEW_INTERVAL_SECONDS)
            try:
                extended = await lock.extend(_CHAT_LOCK_TTL_SECONDS, replace_ttl=True)
                # pyrefly: ignore[unnecessary-comparison]
                if extended is False:
                    raise RuntimeError("Redis no longer considers this request the lock owner.")
            except Exception:
                logger.exception("[chat] conversation lock renewal failed; stopping stream")
                lock_lost.set()
                return

    async def generator() -> AsyncIterator[str]:
        renewal_task = asyncio.create_task(renew_lock())
        stream_iterator = _stream_chat(
            principal=principal,
            thread_id=thread_id,
            payload=payload,
            db=db,
            redis=redis,
        )
        pending_next: asyncio.Future[str] | None = None
        lock_lost_waiter: asyncio.Task | None = None
        try:
            while True:
                pending_next = asyncio.ensure_future(stream_iterator.__anext__())
                lock_lost_waiter = asyncio.create_task(lock_lost.wait())
                completed, _ = await asyncio.wait(
                    {pending_next, lock_lost_waiter},
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if lock_lost_waiter in completed and lock_lost.is_set():
                    pending_next.cancel()
                    await asyncio.gather(pending_next, return_exceptions=True)
                    pending_next = None
                    yield _sse_error(
                        "This response was interrupted because the conversation lock was lost. "
                        "Please retry."
                    )
                    yield _sse_done()
                    return

                lock_lost_waiter.cancel()
                await asyncio.gather(lock_lost_waiter, return_exceptions=True)
                lock_lost_waiter = None
                try:
                    chunk = pending_next.result()
                except StopAsyncIteration:
                    pending_next = None
                    break
                pending_next = None
                yield chunk
        finally:
            if pending_next is not None and not pending_next.done():
                pending_next.cancel()
                await asyncio.gather(pending_next, return_exceptions=True)
            if lock_lost_waiter is not None and not lock_lost_waiter.done():
                lock_lost_waiter.cancel()
                await asyncio.gather(lock_lost_waiter, return_exceptions=True)
            try:
                await stream_iterator.aclose()
            finally:
                renewal_task.cancel()
                await asyncio.gather(renewal_task, return_exceptions=True)
                try:
                    owned_result = lock.owned()
                    if await owned_result if inspect.isawaitable(owned_result) else owned_result:
                        await lock.release()
                except Exception:
                    logger.exception("[chat] failed to release conversation lock")

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


ALLOWED_ATTACHMENT_MIME_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/gif",
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.oasis.opendocument.spreadsheet",
    "text/plain",
    "text/markdown",
    "text/csv",
    "text/tab-separated-values",
} | set(SUPPORTED_AUDIO_MIME_TYPES)


@router.get(
    "/chat/attachments/{file_id}/url",
    response_model=ChatAttachmentDownloadUrlResponse,
    summary="Renew a short-lived attachment download URL",
)
async def renew_chat_attachment_url(
    file_id: uuid.UUID,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> ChatAttachmentDownloadUrlResponse:
    """Issue a short-lived URL for an attachment owned by the authenticated user."""
    from api.storage.factory import get_storage_adapter

    storage_key = f"chat-attachments/{principal.user_id}/{file_id}"
    url = await get_storage_adapter().get_signed_url(key=storage_key, expires_in_seconds=300)
    return ChatAttachmentDownloadUrlResponse(url=url, expires_in_seconds=300)


@router.post(
    "/chat/attachments/upload",
    response_model=ChatAttachmentUploadResponse,
    status_code=201,
    summary="Upload an attachment for a chat session",
)
async def upload_chat_attachment(
    file: UploadFile = File(...),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> ChatAttachmentUploadResponse:
    """
    Upload a file for chat and return its durable ID plus a short-lived preview URL.
    """
    raw_content = await file.read(MAX_CHAT_ATTACHMENT_BYTES + 1)
    size_bytes = len(raw_content)

    if size_bytes > MAX_CHAT_ATTACHMENT_BYTES:
        raise PayloadTooLargeError(
            f"File size {size_bytes} exceeds limit of {MAX_CHAT_ATTACHMENT_BYTES} bytes."
        )

    content_type = file.content_type or "application/octet-stream"
    if content_type not in ALLOWED_ATTACHMENT_MIME_TYPES:
        raise UnprocessableEntityError(f"Unsupported file type: {content_type}")

    signatures = {
        "image/jpeg": raw_content.startswith(b"\xff\xd8\xff"),
        "image/png": raw_content.startswith(b"\x89PNG\r\n\x1a\n"),
        "image/webp": (
            len(raw_content) >= 12 and raw_content[:4] == b"RIFF" and raw_content[8:12] == b"WEBP"
        ),
        "image/gif": raw_content.startswith((b"GIF87a", b"GIF89a")),
        "application/pdf": raw_content.startswith(b"%PDF-"),
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document": (
            raw_content.startswith(b"PK\x03\x04")
        ),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": (
            raw_content.startswith(b"PK\x03\x04")
        ),
        "application/vnd.oasis.opendocument.spreadsheet": raw_content.startswith(b"PK\x03\x04"),
    }
    if content_type in signatures and not signatures[content_type]:
        raise UnprocessableEntityError("File contents do not match the declared file type.")
    if content_type.startswith("audio/") and not has_valid_audio_signature(
        raw_content, content_type
    ):
        raise UnprocessableEntityError("Audio contents do not match the declared file type.")
    if content_type in {"text/plain", "text/markdown", "text/csv", "text/tab-separated-values"}:
        try:
            raw_content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise UnprocessableEntityError("Text attachments must be valid UTF-8.") from exc

    original_filename = file.filename or "attachment.bin"
    safe_filename = (
        re.sub(
            r"[^A-Za-z0-9._-]+",
            "_",
            original_filename.replace("\\", "/").rsplit("/", 1)[-1],
        ).strip("._")[:120]
        or "attachment"
    )
    extension = safe_filename.rsplit(".", 1)[-1].lower() if "." in safe_filename else ""
    allowed_extensions = {
        "image/jpeg": {"jpg", "jpeg"},
        "image/png": {"png"},
        "image/webp": {"webp"},
        "image/gif": {"gif"},
        "application/pdf": {"pdf"},
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document": {"docx"},
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": {"xlsx"},
        "application/vnd.oasis.opendocument.spreadsheet": {"ods"},
        "text/plain": {"txt"},
        "text/markdown": {"md", "markdown"},
        "text/csv": {"csv"},
        "text/tab-separated-values": {"tsv"},
        "audio/mpeg": {"mp3", "mpga"},
        "audio/mp4": {"m4a", "mp4"},
        "audio/x-m4a": {"m4a"},
        "audio/wav": {"wav"},
        "audio/x-wav": {"wav"},
        "audio/webm": {"webm"},
        "audio/ogg": {"ogg", "oga"},
        "audio/flac": {"flac"},
        "audio/aac": {"aac"},
    }
    if extension not in allowed_extensions.get(content_type, set()):
        raise UnprocessableEntityError(
            "The filename extension does not match the declared file type."
        )
    if content_type == ("application/vnd.openxmlformats-officedocument.wordprocessingml.document"):
        KnowledgeService._validate_upload(
            filename=safe_filename,
            content_type=content_type,
            data=raw_content,
        )

    file_id = uuid.uuid4()
    # Storage paths are generated only from trusted IDs, never client filenames.
    storage_key = f"chat-attachments/{principal.user_id}/{file_id}"

    from api.storage.factory import get_storage_adapter

    storage = get_storage_adapter()
    await storage.put_object(
        key=storage_key,
        data=raw_content,
        content_type=content_type,
    )

    try:
        url = await storage.get_signed_url(key=storage_key, expires_in_seconds=86400 * 7)
    except Exception:
        try:
            await storage.delete_object(key=storage_key)
        except Exception:
            logger.exception("Could not clean up chat attachment key=%s", storage_key)
        raise

    return ChatAttachmentUploadResponse(
        file_id=file_id,
        storage_key=storage_key,
        filename=safe_filename,
        content_type=content_type,
        size_bytes=size_bytes,
        url=url,
        expires_in_seconds=86400 * 7,
    )
