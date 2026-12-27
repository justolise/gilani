"""
Knowledge domain repository.

All DB access goes through this repository — the service layer never
touches SQLAlchemy directly.  Transaction boundaries are owned by the caller
(service or background task), not by the repository.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from api.db.models.knowledge import Note, NoteChunk


class KnowledgeRepository:
    """Data-access layer for the knowledge domain (Note, NoteChunk)."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # ------------------------------------------------------------------
    # Note CRUD
    # ------------------------------------------------------------------

    async def create_note(
        self,
        *,
        user_id: uuid.UUID,
        title: str,
        storage_key: str,
    ) -> Note:
        """Persist a new Note in *processing* status."""
        note = Note(
            user_id=user_id,
            title=title,
            storage_key=storage_key,
            status="processing",
        )
        self._session.add(note)
        await self._session.flush()
        await self._session.refresh(note)
        return note

    async def get_note(self, *, note_id: uuid.UUID, user_id: uuid.UUID) -> Note | None:
        """Fetch a single note (RLS: user_id must match)."""
        result = await self._session.execute(
            select(Note).where(Note.id == note_id, Note.user_id == user_id)
        )
        return result.scalar_one_or_none()

    async def list_notes(
        self,
        *,
        user_id: uuid.UUID,
        limit: int = 20,
        offset: int = 0,
        status: str | None = None,
        search: str | None = None,
    ) -> tuple[Sequence[Note], int]:
        """Return a filtered page of notes and the total count."""
        q = select(Note).where(Note.user_id == user_id)
        if status:
            q = q.where(Note.status == status)
        search_term = search.strip() if search else ""
        if search_term:
            pattern = f"%{search_term}%"
            q = q.where(or_(Note.title.ilike(pattern), Note.summary.ilike(pattern)))

        count_q = select(func.count()).select_from(q.subquery())
        total_result = await self._session.execute(count_q)
        total = total_result.scalar_one()

        q = q.order_by(Note.created_at.desc()).limit(limit).offset(offset)
        rows = await self._session.execute(q)
        return rows.scalars().all(), total

    async def set_note_status(
        self,
        *,
        note_id: uuid.UUID,
        status: str,
        summary: str | None = None,
    ) -> None:
        """Update processing status (called by the background worker)."""
        values: dict[str, object] = {"status": status}
        if summary is not None:
            values["summary"] = summary

        await self._session.execute(update(Note).where(Note.id == note_id).values(**values))

    # ------------------------------------------------------------------
    # NoteChunk CRUD
    # ------------------------------------------------------------------

    async def bulk_insert_chunks(self, chunks: list[NoteChunk]) -> None:
        """Bulk-insert pre-built NoteChunk objects (used by ingest pipeline)."""
        self._session.add_all(chunks)
        await self._session.flush()

    async def semantic_search(
        self,
        *,
        user_id: uuid.UUID,
        embedding: list[float],
        limit: int = 5,
        min_score: float = 0.60,
    ) -> list[tuple[NoteChunk, float]]:
        """
        Cosine-similarity search over the caller's NoteChunk embeddings.

        Returns list of (chunk, similarity_score) pairs ordered by relevance.
        Only chunks belonging to *user_id* are searched (RLS layer).
        """
        from pgvector.sqlalchemy import Vector  # type: ignore[import-untyped]
        from sqlalchemy import cast

        embedding_col = NoteChunk.embedding
        distance_expr = embedding_col.cosine_distance(cast(embedding, Vector(768)))

        result = await self._session.execute(
            select(NoteChunk, (1 - distance_expr).label("score"))
            .where(NoteChunk.user_id == user_id)
            .where(NoteChunk.embedding.is_not(None))
            .where((1 - distance_expr) >= min_score)
            .order_by(distance_expr)
            .limit(limit)
        )
        return [(row.NoteChunk, float(row.score)) for row in result]

    async def get_chunks_for_note(
        self,
        *,
        note_id: uuid.UUID,
        user_id: uuid.UUID,
        limit: int = 12,
    ) -> list[NoteChunk]:
        """Return ordered chunks belonging to a specific user note."""
        result = await self._session.execute(
            select(NoteChunk)
            .where(NoteChunk.note_id == note_id, NoteChunk.user_id == user_id)
            .order_by(NoteChunk.chunk_index.asc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def delete_note_chunks(self, *, note_id: uuid.UUID) -> None:
        """Remove all chunks for a note (e.g., before re-ingestion)."""
        from sqlalchemy import delete

        await self._session.execute(delete(NoteChunk).where(NoteChunk.note_id == note_id))

    async def delete_note(self, *, note_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        """Remove a note and all its chunks."""
        from sqlalchemy import delete

        await self.delete_note_chunks(note_id=note_id)
        stmt = delete(Note).where(Note.id == note_id, Note.user_id == user_id)
        res = await self._session.execute(stmt)
        return bool(res.rowcount)  # type: ignore[attr-defined]
