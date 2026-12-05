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
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db
from api.core.errors import UnprocessableEntityError
from api.schemas.knowledge import (
    NoteListResponse,
    NoteQueryParams,
    NoteResponse,
    NoteUploadResponse,
)
from api.services.knowledge_service import KnowledgeService

notes_router = APIRouter(prefix="/notes", tags=["notes"])

_ALLOWED_CONTENT_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "text/plain",
    "text/markdown",
    "image/jpeg",
    "image/png",
    "image/webp",
}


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
) -> NoteUploadResponse:
    content_type = file.content_type or "application/octet-stream"

    if content_type not in _ALLOWED_CONTENT_TYPES:
        raise UnprocessableEntityError(
            f"Unsupported file type: {content_type!r}. Allowed: PDF, DOCX, plain text, Markdown."
        )

    data = await file.read()
    svc = KnowledgeService(db)
    return await svc.upload_note(
        user_id=principal.user_id,
        filename=file.filename or "upload",
        content_type=content_type,
        data=data,
    )


@notes_router.get(
    "",
    response_model=NoteListResponse,
    summary="List user notes",
)
async def list_notes(
    limit: int = Query(default=20, ge=1, le=100, description="Page size"),
    offset: int = Query(default=0, ge=0, description="Page offset"),
    status: str | None = Query(
        default=None, description="Filter by status (processing/ready/failed)"
    ),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> NoteListResponse:
    params = NoteQueryParams(limit=limit, offset=offset, status=status)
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
) -> NoteResponse:
    svc = KnowledgeService(db)
    return await svc.retry_note(note_id=note_id, user_id=principal.user_id)
