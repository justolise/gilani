"""
Knowledge service.

Owns transaction boundaries for the knowledge domain.
Orchestrates: upload → storage → enqueue ingest job → return response.
Also provides RAG retrieval used by the chat pipeline.
"""

from __future__ import annotations

import logging
import uuid
from typing import TYPE_CHECKING

from sqlalchemy.ext.asyncio import AsyncSession

from api.core.config import settings
from api.core.errors import NotFoundError, ServiceUnavailableError, UnprocessableEntityError
from api.db.models.knowledge import Note
from api.db.repositories.knowledge_repository import KnowledgeRepository
from api.db.repositories.vector_repository import VectorRepository
from api.schemas.knowledge import (
    IngestDocumentPayload,
    NoteChunkResponse,
    NoteListResponse,
    NoteQueryParams,
    NoteResponse,
    NoteUploadResponse,
    RAGContext,
)
from api.storage.base import StoredObject

if TYPE_CHECKING:
    pass

# Maximum file size for user note uploads (env-configurable)
_MAX_BYTES = settings.note_max_upload_bytes
_EMBED_BATCH_SIZE = 100  # embed_content accepts up to 100 texts per request
_ALLOWED_TYPES = frozenset(
    [
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "text/plain",
        "text/markdown",
        "image/jpeg",
        "image/png",
        "image/webp",
    ]
)


class EmbeddingQuotaExceededError(RuntimeError):
    """Raised when the embedding provider explicitly reports exhausted quota."""


def _is_embedding_quota_error(exc: Exception) -> bool:
    """Recognise provider quota exhaustion without treating network errors as quota failures."""
    code = getattr(exc, "code", None)
    status = str(getattr(exc, "status", "")).upper()
    message = str(exc).upper()
    return (
        code == 429
        or status == "RESOURCE_EXHAUSTED"
        or "RESOURCE_EXHAUSTED" in message
        or ("429" in message and "QUOTA" in message)
    )


class KnowledgeService:
    """
    Business logic for the knowledge domain.

    Transaction management:
        - Each public method opens/closes its own transaction.
        - The ingest worker owns its own session.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._repo = KnowledgeRepository(session)
        self._vector_repo = VectorRepository(session)

    # ------------------------------------------------------------------
    # Upload
    # ------------------------------------------------------------------

    async def upload_note(
        self,
        *,
        user_id: uuid.UUID,
        filename: str,
        content_type: str,
        data: bytes,
    ) -> NoteUploadResponse:
        """
        Accept a document upload:
        1. Validate size + type
        2. Store raw file via StorageAdapter
        3. Create Note record (status=processing)
        4. Enqueue ingest Arq job
        """
        self._validate_upload(filename=filename, content_type=content_type, data=data)

        # 1. Upload to storage
        from api.storage.factory import get_storage_adapter

        storage = get_storage_adapter()
        storage_key = f"notes/{user_id}/{uuid.uuid4()}/{filename}"
        _obj: StoredObject = await storage.put_object(
            key=storage_key,
            data=data,
            content_type=content_type,
        )

        # 2. Persist Note record
        note = await self._repo.create_note(
            user_id=user_id,
            title=filename,
            storage_key=storage_key,
        )
        await self._session.commit()

        # 3. Enqueue background ingest job
        await self._enqueue_ingest(
            note_id=note.id,
            user_id=user_id,
            storage_key=storage_key,
            title=filename,
        )

        return NoteUploadResponse(
            note_id=note.id,
            title=note.title,
            status=note.status,
        )

    # ------------------------------------------------------------------
    # List / get
    # ------------------------------------------------------------------

    async def list_notes(
        self,
        *,
        user_id: uuid.UUID,
        params: NoteQueryParams,
    ) -> NoteListResponse:
        notes, total = await self._repo.list_notes(
            user_id=user_id,
            limit=params.limit,
            offset=params.offset,
            status=params.status,
        )
        return NoteListResponse(
            items=[NoteResponse.model_validate(n) for n in notes],
            total=total,
            limit=params.limit,
            offset=params.offset,
        )

    async def get_note(self, *, note_id: uuid.UUID, user_id: uuid.UUID) -> NoteResponse:
        note: Note | None = await self._repo.get_note(note_id=note_id, user_id=user_id)
        if note is None:
            raise NotFoundError("Note not found.")
        return NoteResponse.model_validate(note)

    async def delete_note(self, *, note_id: uuid.UUID, user_id: uuid.UUID) -> None:
        deleted = await self._repo.delete_note(note_id=note_id, user_id=user_id)
        if not deleted:
            raise NotFoundError("Note not found.")
        await self._session.commit()

    async def retry_note(self, *, note_id: uuid.UUID, user_id: uuid.UUID) -> NoteResponse:
        note = await self._repo.get_note(note_id=note_id, user_id=user_id)
        if note is None:
            raise NotFoundError("Note not found.")
        if not note.storage_key:
            raise NotFoundError("Note has no stored document to retry processing from.")

        await self._repo.delete_note_chunks(note_id=note_id)
        await self._repo.set_note_status(note_id=note_id, status="processing")
        await self._session.commit()

        # Enqueue re-ingestion
        await self._enqueue_ingest(
            note_id=note_id,
            user_id=user_id,
            storage_key=note.storage_key,
            title=note.title,
        )
        return NoteResponse.model_validate(note)

    # ------------------------------------------------------------------
    # RAG retrieval (called from chat pipeline)
    # ------------------------------------------------------------------

    async def retrieve_context(
        self,
        *,
        user_id: uuid.UUID,
        query: str,
        limit: int = 5,
    ) -> RAGContext:
        """
        Embed *query* and retrieve the most relevant NoteChunk content.

        Returns RAGContext.empty() when embedding is unavailable or no chunks match.
        """
        embedding = await self._embed(query)
        if embedding is None:
            return RAGContext.empty()

        pairs = await self._vector_repo.search_user_note_chunks(
            user_id=user_id,
            embedding=embedding,
            limit=limit,
        )
        if not pairs:
            return RAGContext.empty()

        chunks = [
            NoteChunkResponse(
                chunk_id=chunk.id,
                note_id=chunk.note_id,
                content=chunk.content,
                score=score,
            )
            for chunk, score in pairs
        ]
        formatted = "\n---\n".join(c.content for c in chunks)
        return RAGContext(chunks=chunks, formatted=formatted)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _validate_upload(*, filename: str, content_type: str, data: bytes) -> None:
        if len(data) > _MAX_BYTES:
            raise UnprocessableEntityError(
                f"File exceeds maximum allowed size of {_MAX_BYTES // (1024 * 1024)} MB"
            )
        if content_type not in _ALLOWED_TYPES:
            raise UnprocessableEntityError(
                f"Unsupported file type: {content_type!r}. "
                "Allowed: PDF, DOCX, plain text, Markdown."
            )

    @staticmethod
    async def _embed(text: str, *, task_type: str = "RETRIEVAL_QUERY") -> list[float] | None:
        """Embed a single text (default: a search query). Returns None on failure."""
        try:
            results = await KnowledgeService._embed_batch([text], task_type=task_type)
        except EmbeddingQuotaExceededError:
            logging.getLogger(__name__).warning(
                "Embedding quota is exhausted; skipping note-context retrieval for this request."
            )
            return None
        return results[0]

    @staticmethod
    async def _embed_batch(
        texts: list[str], *, task_type: str = "RETRIEVAL_DOCUMENT"
    ) -> list[list[float] | None]:
        """
        Embed many texts in batches of up to 100 per API call.

        Returns a list parallel to *texts*. A failed batch yields None entries
        for its texts only; other batches still succeed.
        """

        log = logging.getLogger(__name__)
        out: list[list[float] | None] = [None] * len(texts)
        if not texts:
            return out

        api_key = settings.embedding_api_key or settings.gemini_api_key
        if not api_key:
            return out

        try:
            import google.genai as genai  # type: ignore[import-untyped]
            from google.genai import types as genai_types  # type: ignore[import-untyped]
        except ModuleNotFoundError:
            log.warning("google-genai not installed; skipping embeddings.")
            return out

        client = genai.Client(api_key=api_key)
        config = genai_types.EmbedContentConfig(
            task_type=task_type,
            output_dimensionality=768,
        )
        size = _EMBED_BATCH_SIZE

        for start in range(0, len(texts), size):
            batch = texts[start : start + size]
            try:
                response = await client.aio.models.embed_content(
                    model=settings.embedding_model,
                    contents=batch,
                    config=config,
                )
                raw_embeddings = response.embeddings or []
                vectors: list[list[float] | None] = [
                    list(e.values) if e.values is not None else None for e in raw_embeddings
                ]
                if len(vectors) != len(batch):
                    log.warning(
                        "Embedding count mismatch (%d != %d); skipping batch.",
                        len(vectors),
                        len(batch),
                    )
                    continue
                out[start : start + len(batch)] = vectors
            except Exception as exc:
                if _is_embedding_quota_error(exc):
                    log.error(
                        "Embedding provider quota exhausted; note ingestion must wait for quota reset "
                        "or an available free-tier API key."
                    )
                    raise EmbeddingQuotaExceededError(
                        "The embedding provider quota is exhausted. Retry after the free quota resets "
                        "or configure an API key with available free-tier quota."
                    ) from exc
                log.warning("Embedding batch failed: %s", str(exc)[:200])
        return out

    async def _enqueue_ingest(
        self,
        *,
        note_id: uuid.UUID,
        user_id: uuid.UUID,
        storage_key: str,
        title: str,
    ) -> None:
        """Enqueue ingestion and fail the note visibly if Redis is unavailable."""
        redis_pool = None
        try:
            import arq  # type: ignore[import-untyped]

            redis_url = settings.arq_redis_url or settings.redis_url
            redis_settings = arq.connections.RedisSettings.from_dsn(redis_url)
            redis_pool = await arq.create_pool(redis_settings)
            payload = IngestDocumentPayload(
                note_id=note_id,
                user_id=user_id,
                storage_key=storage_key,
                title=title,
            )
            job = await redis_pool.enqueue_job(
                "ingest_document",
                payload.model_dump(mode="json"),
            )
            if job is None:
                raise RuntimeError("Arq did not create an ingestion job.")

        except Exception as exc:
            logging.getLogger(__name__).exception(
                "Failed to enqueue note ingestion note_id=%s",
                note_id,
            )
            try:
                await self._repo.set_note_status(note_id=note_id, status="failed")
                await self._session.commit()
            except Exception:
                await self._session.rollback()
                logging.getLogger(__name__).exception(
                    "Could not mark note failed after enqueue error note_id=%s",
                    note_id,
                )
            raise ServiceUnavailableError(
                "Note processing could not be started. Please retry processing."
            ) from exc

        finally:
            if redis_pool is not None:
                try:
                    await redis_pool.aclose()
                except Exception:
                    logging.getLogger(__name__).warning(
                        "Failed to close Redis pool after enqueue note_id=%s",
                        note_id,
                        exc_info=True,
                    )
