"""
Knowledge domain schemas.

All types are provider-neutral and serialization-safe.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class NoteResponse(BaseModel):
    """Public representation of a user note (returned from GET /v1/notes)."""

    id: uuid.UUID
    title: str
    status: str  # processing | ready | failed
    summary: str | None
    content: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class NoteListResponse(BaseModel):
    """Paginated list of notes."""

    items: list[NoteResponse]
    total: int
    limit: int
    offset: int


class NoteUploadResponse(BaseModel):
    """Returned immediately after a file upload is accepted (async processing)."""

    note_id: uuid.UUID
    title: str
    status: str  # always "processing" at upload time
    message: str = "Document accepted for processing. Poll GET /v1/notes/{id} for status."


class NoteChunkResponse(BaseModel):
    """A single retrieved RAG chunk (internal use / debugging)."""

    chunk_id: uuid.UUID
    note_id: uuid.UUID
    content: str
    score: float  # cosine similarity score


class RAGCitation(BaseModel):
    """Traceable citation metadata for one retrieved source chunk."""

    citation_id: str
    source_type: str
    source_id: uuid.UUID
    chunk_id: uuid.UUID
    chunk_index: int
    title: str
    score: float
    curriculum: str | None = None
    subject: str | None = None
    level: str | None = None
    resource_type: str | None = None
    source_class: str | None = None
    academic_year: int | None = None
    language: str | None = None
    page_numbers: list[int] = Field(default_factory=list)
    source_url: str | None = None
    source_attribution: str | None = None
    license_name: str | None = None
    license_url: str | None = None
    jurisdiction: str | None = None
    awarding_body: str | None = None
    qualification: str | None = None
    pathway: str | None = None
    assessment_type: str | None = None
    learning_outcome: str | None = None
    syllabus_edition: str | None = None
    effective_date: str | None = None


class RAGContext(BaseModel):
    """Assembled RAG context and its auditable source citations."""

    chunks: list[NoteChunkResponse]
    formatted: str  # ready-to-inject string for prompt_builder
    citations: list[RAGCitation] = Field(default_factory=list)

    @classmethod
    def empty(cls) -> RAGContext:
        return cls(chunks=[], formatted="", citations=[])


class IngestDocumentPayload(BaseModel):
    """Arq job payload for the document_ingest background task."""

    note_id: uuid.UUID
    user_id: uuid.UUID
    storage_key: str
    title: str

    @field_validator("storage_key")
    @classmethod
    def key_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("storage_key must not be empty")
        return v


class NoteQueryParams(BaseModel):
    """Query parameters for GET /v1/notes."""

    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)
    status: str | None = None  # filter by status
    search: str | None = Field(default=None, max_length=200)
