"""
Notes endpoints — Phase 5.

Routes:
  POST  /v1/notes/upload   — Upload a document for async ingestion
  GET   /v1/notes          — List user's notes (paginated)
  GET   /v1/notes/{id}     — Get a single note

All routes require a valid JWT (get_current_user dependency).
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, Query, UploadFile
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.config import settings
from api.core.dependencies import get_db, get_redis
from api.core.errors import PayloadTooLargeError, UnprocessableEntityError
from api.schemas.knowledge import (
    NoteListResponse,
    NoteQueryParams,
    NoteResponse,
    NoteUploadResponse,
)
from api.services.knowledge_service import KnowledgeService
from api.services.rate_limiter_service import (
    RateLimiterService,
    resolve_user_plan_key,
)

notes_router = APIRouter(prefix="/notes", tags=["notes"])

_ALLOWED_CONTENT_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.oasis.opendocument.text",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.oasis.opendocument.spreadsheet",
    "text/plain",
    "text/markdown",
    "text/csv",
    "text/tab-separated-values",
    "image/jpeg",
    "image/png",
    "image/webp",
}

_EXT_TO_NOTE_MIME = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "odt": "application/vnd.oasis.opendocument.text",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "ods": "application/vnd.oasis.opendocument.spreadsheet",
    "txt": "text/plain",
    "md": "text/markdown",
    "markdown": "text/markdown",
    "csv": "text/csv",
    "tsv": "text/tab-separated-values",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "webp": "image/webp",
}


def _normalize_note_content_type(raw_type: str | None, filename: str | None) -> str:
    ct = (raw_type or "").split(";", maxsplit=1)[0].strip().lower()
    if ct == "text/x-markdown":
        return "text/markdown"
    if ct in {"application/csv", "text/comma-separated-values"}:
        return "text/csv"
    if ct in {"", "application/octet-stream", "binary/octet-stream"} and filename:
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        return _EXT_TO_NOTE_MIME.get(ext, ct or "application/octet-stream")
    return ct or "application/octet-stream"


@notes_router.post(
    "/upload",
    response_model=NoteUploadResponse,
    status_code=202,
    summary="Upload a document for async ingestion",
    description=(
        "Accepts a PDF, DOCX, TXT or Markdown file. "
        "Returns immediately (HTTP 202) while the ingest pipeline processes it in the background. "
        "Poll GET /v1/notes/{id} to check status."
    ),
)
async def upload_note(
    file: UploadFile = File(..., description="Document to upload (PDF / DOCX / TXT / MD)"),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
    redis: Redis | None = Depends(get_redis),
) -> NoteUploadResponse:
    content_type = _normalize_note_content_type(file.content_type, file.filename)

    if content_type not in _ALLOWED_CONTENT_TYPES:
        raise UnprocessableEntityError(
            f"Unsupported file type: {content_type!r}. "
            "Allowed: PDF, DOCX, ODT, XLSX, ODS, CSV, TSV, TXT, Markdown, or image."
        )

    plan_key = await resolve_user_plan_key(db, principal.user_id)
    limiter = RateLimiterService(redis)
    await limiter.check_and_consume(principal.user_id, "notes", plan_key=plan_key)

    try:
        data = await file.read(settings.note_max_upload_bytes + 1)
        if len(data) > settings.note_max_upload_bytes:
            raise PayloadTooLargeError(
                f"File exceeds the {settings.note_max_upload_bytes}-byte upload limit."
            )
        svc = KnowledgeService(db)
        return await svc.upload_note(
            user_id=principal.user_id,
            filename=file.filename or "upload",
            content_type=content_type,
            data=data,
        )
    except Exception:
        await limiter.refund(principal.user_id, "notes")
        raise


@notes_router.get(
    "",
    response_model=NoteListResponse,
    summary="List user notes",
)
async def list_notes(
    limit: int = Query(default=20, ge=1, le=100, description="Page size"),
    offset: int = Query(default=0, ge=0, description="Page offset"),
    search: str | None = Query(
        default=None,
        max_length=200,
        description="Search title and summary",
    ),
    status: str | None = Query(
        default=None, description="Filter by status (processing/ready/failed)"
    ),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> NoteListResponse:
    params = NoteQueryParams(limit=limit, offset=offset, status=status, search=search)
    svc = KnowledgeService(db)
    return await svc.list_notes(user_id=principal.user_id, params=params)


@notes_router.get(
    "/{note_id}",
    response_model=NoteResponse,
    summary="Get a single note",
)
async def get_note(
    note_id: uuid.UUID,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> NoteResponse:
    svc = KnowledgeService(db)
    return await svc.get_note(note_id=note_id, user_id=principal.user_id)


@notes_router.delete(
    "/{note_id}",
    status_code=204,
    summary="Delete a note",
)
async def delete_note(
    note_id: uuid.UUID,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> None:
    svc = KnowledgeService(db)
    await svc.delete_note(note_id=note_id, user_id=principal.user_id)


@notes_router.post(
    "/{note_id}/retry",
    response_model=NoteResponse,
    summary="Retry a failed note ingestion",
)
async def retry_note(
    note_id: uuid.UUID,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
    redis: Redis | None = Depends(get_redis),
) -> NoteResponse:
    svc = KnowledgeService(db)
    plan_key = await resolve_user_plan_key(db, principal.user_id)
    limiter = RateLimiterService(redis)
    await limiter.check_and_consume(principal.user_id, "notes", plan_key=plan_key)
    try:
        return await svc.retry_note(note_id=note_id, user_id=principal.user_id)
    except Exception:
        await limiter.refund(principal.user_id, "notes")
        raise
