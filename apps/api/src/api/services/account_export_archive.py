"""Build a portable account export archive including original uploaded files."""

from __future__ import annotations

import io
import json
import re
import uuid
import zipfile
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.provisioning import AuthenticatedPrincipal
from api.core.errors import ServiceUnavailableError
from api.db.models.knowledge import GlobalNote, Note
from api.db.models.learning import Message
from api.schemas.settings import AccountExportResponse
from api.storage.factory import get_storage_adapter

MAX_EXPORT_ATTACHMENT_BYTES = 100 * 1024 * 1024


def _safe_filename(value: Any, fallback: str) -> str:
    candidate = str(value or fallback).replace("\\", "/").split("/")[-1]
    candidate = re.sub(r"[^A-Za-z0-9._-]+", "_", candidate).strip("._")
    return candidate[:180] or fallback


async def build_account_export_archive(
    session: AsyncSession,
    principal: AuthenticatedPrincipal,
    export: AccountExportResponse,
) -> bytes:
    """Create a ZIP with the JSON export and user-uploaded source files."""
    note_rows = (
        await session.execute(
            select(Note.id, Note.title, Note.storage_key).where(
                Note.user_id == principal.user_id,
                Note.storage_key.is_not(None),
            )
        )
    ).all()
    shared_rows = (
        await session.execute(
            select(
                GlobalNote.id,
                GlobalNote.title,
                GlobalNote.storage_key,
                GlobalNote.content_type,
            ).where(
                GlobalNote.uploaded_by == principal.user_id,
                GlobalNote.storage_key.is_not(None),
            )
        )
    ).all()
    message_rows = (
        await session.execute(
            select(Message.id, Message.parts).where(Message.user_id == principal.user_id)
        )
    ).all()

    objects: dict[str, tuple[str, str]] = {}
    for note_id, title, key in note_rows:
        if key:
            objects[str(key)] = (
                f"files/notes/{note_id}-{_safe_filename(title, 'note')}",
                "application/octet-stream",
            )
    for resource_id, title, key, content_type in shared_rows:
        if key:
            objects.setdefault(
                str(key),
                (
                    f"files/shared-resources/{resource_id}-{_safe_filename(title, 'resource')}",
                    str(content_type or "application/octet-stream")[:127],
                ),
            )
    for message_id, parts in message_rows:
        if not isinstance(parts, list):
            continue
        for part in parts:
            if not isinstance(part, dict) or not isinstance(part.get("file_id"), str):
                continue
            try:
                file_id = uuid.UUID(part["file_id"])
            except ValueError:
                continue
            key = f"chat-attachments/{principal.user_id}/{file_id}"
            filename = _safe_filename(
                part.get("file_name") or part.get("filename"),
                f"attachment-{file_id}",
            )
            content_type = str(
                part.get("content_type")
                or part.get("mime_type")
                or "application/octet-stream"
            )[:127]
            objects.setdefault(key, (f"files/chat/{message_id}-{filename}", content_type))

    buffer = io.BytesIO()
    manifest: list[dict[str, Any]] = []
    total_bytes = 0
    try:
        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(
                "account-data.json",
                json.dumps(
                    export.model_dump(mode="json"),
                    ensure_ascii=False,
                    indent=2,
                ),
            )
            if objects:
                storage = get_storage_adapter()
                for key, (path, content_type) in objects.items():
                    content = await storage.get_object(key=key)
                    total_bytes += len(content)
                    if total_bytes > MAX_EXPORT_ATTACHMENT_BYTES:
                        raise HTTPException(
                            status_code=413,
                            detail=(
                                "The account export exceeds the 100 MiB "
                                "attachment limit."
                            ),
                        )
                    archive.writestr(path, content)
                    manifest.append(
                        {
                            "path": path,
                            "content_type": content_type,
                            "size_bytes": len(content),
                        }
                    )
            archive.writestr(
                "files/manifest.json",
                json.dumps(
                    {
                        "files_included": len(manifest),
                        "total_size_bytes": total_bytes,
                        "files": manifest,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
            )
    except HTTPException:
        raise
    except Exception as exc:
        raise ServiceUnavailableError(
            "The account export could not retrieve every original uploaded file. "
            "Please retry."
        ) from exc
    return buffer.getvalue()
