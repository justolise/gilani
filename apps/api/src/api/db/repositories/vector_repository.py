"""
Vector repository — dedicated to pgvector similarity queries and RAG retrieval.

Keeps vector operations, dimensions, distance expressions, and index hints
isolated from relational entity repositories.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from pgvector.sqlalchemy import Vector  # type: ignore[import-untyped]
from sqlalchemy import cast, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.db.models.knowledge import GlobalNoteChunk, NoteChunk

if TYPE_CHECKING:
    pass


class VectorRepository:
    """
    Dedicated repository for vector similarity queries on pgvector.
    Does not own transactions; operates within the caller's session.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def has_user_note_chunks(self, *, user_id: uuid.UUID) -> bool:
        """Return True if the user has at least one indexed note chunk."""
        stmt = select(NoteChunk.id).where(NoteChunk.user_id == user_id).limit(1)
        row = (await self._session.execute(stmt)).scalar_one_or_none()
        return row is not None

    async def search_user_note_chunks(
        self,
        *,
        user_id: uuid.UUID,
        embedding: list[float],
        limit: int = 5,
        min_score: float = 0.60,
    ) -> list[tuple[NoteChunk, float]]:
        """
        Cosine-similarity search over NoteChunk embeddings belonging to *user_id*.

        Optimized with RLS boundary check and threshold filtering.
        """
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

    async def search_user_note_chunks_with_sources(
        self,
        *,
        user_id: uuid.UUID,
        embedding: list[float],
        limit: int = 5,
        min_score: float = 0.60,
    ) -> list[tuple[NoteChunk, float, str]]:
        """Retrieve private note chunks with their owning note titles for citations."""
        from api.db.models.knowledge import Note

        distance_expr = NoteChunk.embedding.cosine_distance(cast(embedding, Vector(768)))
        result = await self._session.execute(
            select(NoteChunk, (1 - distance_expr).label("score"), Note.title)
            .join(Note, NoteChunk.note_id == Note.id)
            .where(NoteChunk.user_id == user_id)
            .where(Note.user_id == user_id)
            .where(NoteChunk.embedding.is_not(None))
            .where((1 - distance_expr) >= min_score)
            .order_by(distance_expr)
            .limit(limit)
        )
        return [(row.NoteChunk, float(row.score), str(row.title)) for row in result]

    async def search_global_note_chunks_with_sources(
        self,
        *,
        curriculum: str,
        subject: str,
        embedding: list[float],
        level: str | list[str] | None = None,
        limit: int = 5,
        min_score: float = 0.70,
    ) -> list[tuple[GlobalNoteChunk, float, dict[str, object]]]:
        """Retrieve approved global chunks with citation and licensing metadata."""
        from api.db.models.knowledge import GlobalNote

        distance_expr = GlobalNoteChunk.embedding.cosine_distance(cast(embedding, Vector(768)))
        stmt = (
            select(
                GlobalNoteChunk,
                (1 - distance_expr).label("score"),
                GlobalNote.title,
                GlobalNote.curriculum,
                GlobalNote.subject,
                GlobalNote.level,
                GlobalNote.resource_type,
                GlobalNote.academic_year,
                GlobalNote.language,
                GlobalNote.source_attribution,
                GlobalNote.license_name,
                GlobalNote.license_url,
                GlobalNote.metadata_,
            )
            .join(GlobalNote, GlobalNoteChunk.global_note_id == GlobalNote.id)
            .where(GlobalNote.curriculum == curriculum)
            .where(GlobalNote.subject == subject)
            .where(GlobalNote.publication_status == "published")
            .where(GlobalNote.access_type == "public")
            .where(GlobalNoteChunk.embedding.is_not(None))
            .where((1 - distance_expr) >= min_score)
            .order_by(distance_expr)
            .limit(limit)
        )
        level_values = [level] if isinstance(level, str) else (level or [])
        level_values = [value for value in level_values if value]
        if level_values:
            stmt = stmt.where(
                GlobalNote.level.in_(level_values) | GlobalNote.level.is_(None)
            )
        result = await self._session.execute(stmt)
        return [
            (
                row.GlobalNoteChunk,
                float(row.score),
                {
                    "title": str(row.title),
                    "curriculum": str(row.curriculum),
                    "subject": str(row.subject),
                    "level": row.level,
                    "resource_type": row.resource_type,
                    "academic_year": row.academic_year,
                    "language": row.language,
                    "source_class": (row.metadata_ or {}).get("source_class"),
                    "jurisdiction": (row.metadata_ or {}).get("jurisdiction"),
                    "awarding_body": (row.metadata_ or {}).get("awarding_body"),
                    "qualification": (row.metadata_ or {}).get("qualification"),
                    "pathway": (row.metadata_ or {}).get("pathway"),
                    "assessment_type": (row.metadata_ or {}).get("assessment_type"),
                    "learning_outcome": (row.metadata_ or {}).get("learning_outcome"),
                    "syllabus_edition": (row.metadata_ or {}).get("syllabus_edition"),
                    "effective_date": (row.metadata_ or {}).get("effective_date"),
                    "source_attribution": row.source_attribution,
                    "license_name": row.license_name,
                    "license_url": row.license_url,
                    "source_url": (
                        (row.metadata_ or {}).get("source_url")
                        if isinstance((row.metadata_ or {}).get("source_url"), str)
                        and (row.metadata_ or {}).get("source_url", "").startswith("https://")
                        else None
                    ),
                },
            )
            for row in result
        ]

    async def search_global_note_chunks(
        self,
        *,
        curriculum: str,
        subject: str,
        embedding: list[float],
        limit: int = 5,
        min_score: float = 0.70,
    ) -> list[tuple[GlobalNoteChunk, float]]:
        """
        Cosine-similarity search over GlobalNoteChunk embeddings filtered by curriculum and subject.
        Uses an inner join on GlobalNote to prune candidate chunks before distance ranking.
        """
        from api.db.models.knowledge import GlobalNote

        embedding_col = GlobalNoteChunk.embedding
        distance_expr = embedding_col.cosine_distance(cast(embedding, Vector(768)))

        result = await self._session.execute(
            select(GlobalNoteChunk, (1 - distance_expr).label("score"))
            .join(GlobalNote, GlobalNoteChunk.global_note_id == GlobalNote.id)
            .where(GlobalNote.curriculum == curriculum)
            .where(GlobalNote.subject == subject)
            .where(GlobalNote.publication_status == "published")
            .where(GlobalNote.access_type == "public")
            .where(GlobalNoteChunk.embedding.is_not(None))
            .where((1 - distance_expr) >= min_score)
            .order_by(distance_expr)
            .limit(limit)
        )
        return [(row.GlobalNoteChunk, float(row.score)) for row in result]
