"""
Knowledge service.

Owns transaction boundaries for the knowledge domain.
Orchestrates: upload → storage → enqueue ingest job → return response.
Also provides RAG retrieval used by the chat pipeline.
"""

from __future__ import annotations

import io
import logging
import re
import time
import uuid
import zipfile
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.ai.prompts.tutor import education_level_filters
from api.core.config import settings
from api.core.errors import (
    AppError,
    NotFoundError,
    ServiceUnavailableError,
    UnprocessableEntityError,
)
from api.db.models.knowledge import Note, NoteChunk
from api.db.repositories.knowledge_repository import KnowledgeRepository
from api.db.repositories.vector_repository import VectorRepository
from api.schemas.knowledge import (
    IngestDocumentPayload,
    NoteChunkResponse,
    NoteListResponse,
    NoteQueryParams,
    NoteResponse,
    NoteUploadResponse,
    RAGCitation,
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
    ]
)


def _extract_pdf_page_numbers(content: str) -> list[int]:
    """Read page markers emitted by the PDF extractor without guessing page ranges."""
    pages: set[int] = set()
    for segment in content.split("[PDF page ")[1:]:
        candidate = segment.split("]", 1)[0]
        if candidate.isdigit():
            pages.add(int(candidate))
    return sorted(pages)


class EmbeddingQuotaExceededError(RuntimeError):
    """Raised when the embedding provider explicitly reports exhausted quota."""


def _is_embedding_quota_error(exc: Exception) -> bool:
    """Recognise provider quota exhaustion without treating network errors as quota failures."""
    status = str(getattr(exc, "status", "")).upper()
    message = str(exc).upper()
    return (
        status == "RESOURCE_EXHAUSTED"
        or "RESOURCE_EXHAUSTED" in message
        or ("429" in message and "QUOTA" in message)
    )


def _stitch_note_chunks(parts: list[str], *, max_chars: int = 80_000) -> str:
    """Reassemble ordered note chunks while trimming overlap between adjacent chunks."""
    stitched = ""
    for raw_part in parts:
        part = (raw_part or "").strip()
        if not part:
            continue
        if not stitched:
            stitched = part
        else:
            max_overlap = min(300, len(stitched), len(part))
            overlap = 0
            for candidate in range(max_overlap, 24, -1):
                if stitched.endswith(part[:candidate]):
                    overlap = candidate
                    break
            remainder = part[overlap:].lstrip() if overlap else part
            if remainder:
                stitched = (
                    f"{stitched}\n\n{remainder}" if not overlap else f"{stitched}{part[overlap:]}"
                )
        if len(stitched) >= max_chars:
            return stitched[:max_chars].rstrip()
    return stitched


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

        # Never allow a client filename to create nested or traversal storage paths.
        safe_filename = (
            re.sub(
                r"[^A-Za-z0-9._-]+",
                "_",
                filename.replace("\\", "/").rsplit("/", 1)[-1],
            ).strip("._")[:120]
            or "upload"
        )
        self._validate_upload_filename(safe_filename, content_type)

        # 1. Upload to storage
        from api.storage.factory import get_storage_adapter

        storage = get_storage_adapter()
        storage_key = f"notes/{user_id}/{uuid.uuid4()}/{safe_filename}"
        _obj: StoredObject = await storage.put_object(
            key=storage_key,
            data=data,
            content_type=content_type,
        )

        # 2. Persist Note record. If this fails, remove the already-uploaded
        # object so failed database writes do not leave orphaned storage files.
        try:
            note = await self._repo.create_note(
                user_id=user_id,
                title=safe_filename,
                storage_key=storage_key,
            )
            await self._session.commit()
        except Exception:
            await self._session.rollback()
            try:
                await storage.delete_object(key=storage_key)
            except Exception:
                logging.getLogger(__name__).exception(
                    "Could not clean up orphaned note upload key=%s", storage_key
                )
            raise

        # 3. Enqueue background ingest job
        await self._enqueue_ingest(
            note_id=note.id,
            user_id=user_id,
            storage_key=storage_key,
            title=safe_filename,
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
            search=params.search,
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
        response = NoteResponse.model_validate(note)
        chunks = await self._repo.get_chunks_for_note(
            note_id=note_id,
            user_id=user_id,
            limit=200,
        )
        if chunks:
            response.content = _stitch_note_chunks([chunk.content for chunk in chunks])
        elif note.summary:
            response.content = note.summary
        return response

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
            job_id_suffix=uuid.uuid4().hex,
        )
        return NoteResponse.model_validate(note)

    # ------------------------------------------------------------------
    # RAG retrieval (called from chat pipeline)
    # ------------------------------------------------------------------

    async def has_user_notes(self, user_id: uuid.UUID) -> bool:
        """Return True if the student has any indexed note chunks."""
        try:
            return await self._vector_repo.has_user_note_chunks(user_id=user_id)
        except Exception:
            return False

    async def _find_referenced_notes(
        self,
        *,
        user_id: uuid.UUID,
        query: str,
    ) -> list[Note]:
        """Match notes explicitly named or quoted in the learner's query."""
        normalized_query = " ".join(query.strip().lower().split())
        if not normalized_query:
            return []

        notes, _ = await self._repo.list_notes(
            user_id=user_id,
            limit=50,
            offset=0,
            status="ready",
        )
        if not notes:
            return []

        quoted_terms = [
            " ".join((m[0] or m[1]).strip().lower().split())
            for m in re.findall(r'"([^"]{2,160})"|\'([^\']{2,160})\'', query)
            if (m[0] or m[1]).strip()
        ]

        scored: list[tuple[int, Note]] = []
        for note in notes:
            title_norm = " ".join((note.title or "").strip().lower().split())
            if not title_norm:
                continue
            if any(title_norm == term for term in quoted_terms):
                scored.append((3, note))
            elif any(
                (term in title_norm or title_norm in term)
                for term in quoted_terms
                if len(term) >= 3
            ):
                scored.append((2, note))
            elif len(title_norm) >= 4 and title_norm in normalized_query:
                scored.append((1, note))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [note for _score, note in scored[:2]]

    async def retrieve_context(
        self,
        *,
        user_id: uuid.UUID,
        query: str,
        limit: int = 5,
        curriculum: str | None = None,
        subject: str | None = None,
        level: str | None = None,
    ) -> RAGContext:
        """
        Retrieve private learner notes and, when scope is known, published public
        curriculum resources. The two corpora remain separately labelled.
        """
        referenced_notes = await self._find_referenced_notes(user_id=user_id, query=query)
        personal_pairs: list[tuple[NoteChunk, float, str]] = []
        seen_chunk_ids: set[uuid.UUID] = set()

        for note in referenced_notes:
            note_chunks = await self._repo.get_chunks_for_note(
                note_id=note.id,
                user_id=user_id,
                limit=max(limit, 12),
            )
            for chunk in note_chunks:
                if chunk.id not in seen_chunk_ids:
                    seen_chunk_ids.add(chunk.id)
                    personal_pairs.append((chunk, 1.0, note.title))

        embedding = await self._embed(
            query,
            db=self._session,
            user_id=user_id,
            billing_task_type="rag_query_embedding",
        )
        if embedding is not None:
            semantic_pairs = await self._vector_repo.search_user_note_chunks_with_sources(
                user_id=user_id,
                embedding=embedding,
                limit=limit,
            )
            for chunk, score, title in semantic_pairs:
                if chunk.id not in seen_chunk_ids:
                    seen_chunk_ids.add(chunk.id)
                    personal_pairs.append((chunk, score, title))
        elif not personal_pairs:
            return RAGContext.empty()
        chunks = [
            NoteChunkResponse(
                chunk_id=chunk.id,
                note_id=chunk.note_id,
                content=chunk.content,
                score=score,
            )
            for chunk, score, _title in personal_pairs
        ]
        citations: list[RAGCitation] = []
        context_parts: list[str] = []
        personal_context: list[str] = []
        for index, (chunk, score, title) in enumerate(personal_pairs, start=1):
            citation_id = f"P{index}"
            citations.append(
                RAGCitation(
                    citation_id=citation_id,
                    source_type="private_note",
                    source_id=chunk.note_id,
                    chunk_id=chunk.id,
                    chunk_index=chunk.chunk_index,
                    title=title,
                    score=score,
                    page_numbers=_extract_pdf_page_numbers(chunk.content),
                )
            )
            personal_context.append(
                f"[{citation_id}] Private learner note: {title}; "
                f"chunk {chunk.chunk_index}; similarity {score:.3f}\n{chunk.content}"
            )
        if personal_context:
            context_parts.append(
                "<private_student_notes>\n"
                + "\n---\n".join(personal_context)
                + "\n</private_student_notes>"
            )

        if curriculum and subject and embedding is not None:
            global_pairs = await self._vector_repo.search_global_note_chunks_with_sources(
                curriculum=curriculum,
                subject=subject,
                embedding=embedding,
                level=education_level_filters(curriculum, level) or None,
                limit=limit,
            )
            if global_pairs:
                global_context: list[str] = []
                citation_counts = {"C": 0, "A": 0}
                for chunk, score, source in global_pairs:
                    source_class = (
                        source["source_class"]
                        if isinstance(source["source_class"], str)
                        else "curriculum_resource"
                    )
                    prefix = "A" if source_class == "academic_source" else "C"
                    citation_counts[prefix] += 1
                    citation_id = f"{prefix}{citation_counts[prefix]}"
                    citations.append(
                        RAGCitation(
                            citation_id=citation_id,
                            source_type=source_class,
                            source_id=chunk.global_note_id,
                            chunk_id=chunk.id,
                            chunk_index=chunk.chunk_index,
                            title=str(source["title"]),
                            score=score,
                            curriculum=str(source["curriculum"]),
                            subject=str(source["subject"]),
                            level=source["level"] if isinstance(source["level"], str) else None,
                            resource_type=(
                                source["resource_type"]
                                if isinstance(source["resource_type"], str)
                                else None
                            ),
                            source_class=(
                                source["source_class"]
                                if isinstance(source["source_class"], str)
                                else None
                            ),
                            academic_year=(
                                source["academic_year"]
                                if isinstance(source["academic_year"], int)
                                else None
                            ),
                            language=(
                                source["language"] if isinstance(source["language"], str) else None
                            ),
                            page_numbers=_extract_pdf_page_numbers(chunk.content),
                            source_url=(
                                source["source_url"]
                                if isinstance(source["source_url"], str)
                                else None
                            ),
                            source_attribution=(
                                source["source_attribution"]
                                if isinstance(source["source_attribution"], str)
                                else None
                            ),
                            license_name=(
                                source["license_name"]
                                if isinstance(source["license_name"], str)
                                else None
                            ),
                            license_url=(
                                source["license_url"]
                                if isinstance(source["license_url"], str)
                                else None
                            ),
                            jurisdiction=(
                                source["jurisdiction"]
                                if isinstance(source["jurisdiction"], str)
                                else None
                            ),
                            awarding_body=(
                                source["awarding_body"]
                                if isinstance(source["awarding_body"], str)
                                else None
                            ),
                            qualification=(
                                source["qualification"]
                                if isinstance(source["qualification"], str)
                                else None
                            ),
                            pathway=(
                                source["pathway"] if isinstance(source["pathway"], str) else None
                            ),
                            assessment_type=(
                                source["assessment_type"]
                                if isinstance(source["assessment_type"], str)
                                else None
                            ),
                            learning_outcome=(
                                source["learning_outcome"]
                                if isinstance(source["learning_outcome"], str)
                                else None
                            ),
                            syllabus_edition=(
                                source["syllabus_edition"]
                                if isinstance(source["syllabus_edition"], str)
                                else None
                            ),
                            effective_date=(
                                source["effective_date"]
                                if isinstance(source["effective_date"], str)
                                else None
                            ),
                        )
                    )
                    source_label = {
                        "official_curriculum": "Official curriculum source",
                        "approved_learning_resource": "Approved learning resource",
                        "academic_source": "Academic source",
                    }.get(source_class, "Published resource")
                    provenance_fields = (
                        ("jurisdiction", "jurisdiction"),
                        ("awarding_body", "awarding body"),
                        ("qualification", "qualification"),
                        ("pathway", "pathway"),
                        ("assessment_type", "assessment type"),
                        ("learning_outcome", "learning outcome"),
                        ("syllabus_edition", "syllabus edition"),
                        ("effective_date", "effective date"),
                        ("academic_year", "academic year"),
                    )
                    provenance = "; ".join(
                        f"{label}={source[key]}"
                        for key, label in provenance_fields
                        if source.get(key) is not None
                    )
                    provenance_suffix = f"; {provenance}" if provenance else ""
                    global_context.append(
                        f"[{citation_id}] {source_label} {source['curriculum']} "
                        f"{source['subject']} resource: {source['title']}; "
                        f"level={source['level'] or 'unspecified'}{provenance_suffix}; "
                        f"chunk {chunk.chunk_index}; similarity {score:.3f}\n{chunk.content}"
                    )
                context_parts.append(
                    "<published_curriculum_resources>\n"
                    + "\n---\n".join(global_context)
                    + "\n</published_curriculum_resources>"
                )

        return RAGContext(
            chunks=chunks,
            formatted="\n\n".join(context_parts),
            citations=citations,
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _validate_upload_filename(filename: str, content_type: str) -> None:
        extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        allowed_extensions = {
            "application/pdf": {"pdf"},
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document": {"docx"},
            "application/vnd.oasis.opendocument.text": {"odt"},
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": {"xlsx"},
            "application/vnd.oasis.opendocument.spreadsheet": {"ods"},
            "text/plain": {"txt"},
            "text/markdown": {"md", "markdown"},
            "text/csv": {"csv"},
            "text/tab-separated-values": {"tsv"},
            "image/jpeg": {"jpg", "jpeg"},
            "image/png": {"png"},
            "image/webp": {"webp"},
        }
        if extension not in allowed_extensions.get(content_type, set()):
            raise UnprocessableEntityError(
                "The filename extension does not match the declared file type."
            )

    @staticmethod
    def _validate_upload(*, filename: str, content_type: str, data: bytes) -> None:
        if len(data) > _MAX_BYTES:
            raise UnprocessableEntityError(
                f"File exceeds maximum allowed size of {_MAX_BYTES // (1024 * 1024)} MB"
            )
        if content_type not in _ALLOWED_TYPES:
            raise UnprocessableEntityError(
                f"Unsupported file type: {content_type!r}. "
                "Allowed: PDF, DOCX, ODT, XLSX, ODS, CSV, TSV, TXT, Markdown, or image."
            )
        signatures = {
            "application/pdf": data.startswith(b"%PDF-"),
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document": (
                data.startswith(b"PK\x03\x04")
            ),
            "application/vnd.oasis.opendocument.text": data.startswith(b"PK\x03\x04"),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": (
                data.startswith(b"PK\x03\x04")
            ),
            "application/vnd.oasis.opendocument.spreadsheet": data.startswith(b"PK\x03\x04"),
            "image/jpeg": data.startswith(b"\xff\xd8\xff"),
            "image/png": data.startswith(b"\x89PNG\r\n\x1a\n"),
            "image/webp": len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP",
        }
        if content_type in signatures and not signatures[content_type]:
            raise UnprocessableEntityError("File contents do not match the declared file type.")
        if content_type == (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ):
            try:
                with zipfile.ZipFile(io.BytesIO(data)) as archive:
                    entries = archive.infolist()
                    total_uncompressed = sum(entry.file_size for entry in entries)
                    if (
                        len(entries) > 1000
                        or total_uncompressed > 100 * 1024 * 1024
                        or "[Content_Types].xml" not in archive.namelist()
                        or "word/document.xml" not in archive.namelist()
                    ):
                        raise UnprocessableEntityError(
                            "DOCX archive exceeds safe limits or is invalid."
                        )
                    for entry in entries:
                        if (
                            entry.filename.startswith("/")
                            or ".." in entry.filename.split("/")
                            or (
                                entry.file_size > 0
                                and (
                                    entry.compress_size == 0
                                    or entry.file_size / entry.compress_size > 200
                                )
                            )
                        ):
                            raise UnprocessableEntityError("DOCX archive contains unsafe entries.")
            except zipfile.BadZipFile as exc:
                raise UnprocessableEntityError(
                    "The DOCX file is not a valid Office document."
                ) from exc
        if content_type in {"text/plain", "text/markdown"}:
            try:
                data.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise UnprocessableEntityError("Text uploads must be valid UTF-8.") from exc

    @staticmethod
    async def _resolve_embedding_targets(
        db: AsyncSession,
        *,
        user_id: uuid.UUID,
        billing_task_type: str,
    ) -> tuple[list[tuple[str, str]], str | None]:
        """Resolve the user's enabled embedding policy to dimension-compatible Gemini models."""
        from api.db.models.ai_billing import AIModelCatalog, AITaskRoutingPolicy
        from api.db.models.commerce import Subscription
        from api.db.session import set_rls_user_context

        if not settings.ai_model_routing_enabled:
            return [("gemini", settings.embedding_model)], None

        if not (settings.embedding_api_key or settings.gemini_api_key):
            raise AppError(
                "AI_EMBEDDING_PROVIDER_UNAVAILABLE",
                "The configured embedding provider credentials are unavailable.",
                503,
            )

        await set_rls_user_context(db, user_id)
        now = datetime.now(UTC)
        subscription_result = await db.execute(
            select(Subscription.plan_key)
            .where(
                Subscription.user_id == user_id,
                Subscription.status == "active",
                (Subscription.expires_at.is_(None)) | (Subscription.expires_at > now),
            )
            .order_by(Subscription.created_at.desc())
            .limit(1)
        )
        plan_key = subscription_result.scalar_one_or_none() or "free"

        policy_result = await db.execute(
            select(AITaskRoutingPolicy)
            .where(
                AITaskRoutingPolicy.task_type == billing_task_type,
                AITaskRoutingPolicy.plan_key == plan_key,
                AITaskRoutingPolicy.enabled.is_(True),
            )
            .limit(1)
        )
        policy = policy_result.scalar_one_or_none()
        if policy is None:
            policy_result = await db.execute(
                select(AITaskRoutingPolicy)
                .where(
                    AITaskRoutingPolicy.task_type == billing_task_type,
                    AITaskRoutingPolicy.plan_key == "*",
                    AITaskRoutingPolicy.enabled.is_(True),
                )
                .limit(1)
            )
            policy = policy_result.scalar_one_or_none()
        if policy is None:
            raise AppError(
                "AI_ROUTING_POLICY_NOT_CONFIGURED",
                f"No enabled AI routing policy is configured for {billing_task_type}/{plan_key}.",
                503,
            )

        ordered_ids = [policy.primary_model_id]
        if policy.allow_fallback:
            ordered_ids.extend(
                uuid.UUID(model_id) for model_id in (policy.fallback_model_ids or [])
            )
        model_result = await db.execute(
            select(AIModelCatalog).where(
                AIModelCatalog.id.in_(ordered_ids),
                AIModelCatalog.enabled.is_(True),
                AIModelCatalog.supported_tasks.contains([billing_task_type]),
            )
        )
        models_by_id = {model.id: model for model in model_result.scalars().all()}

        primary = models_by_id.get(policy.primary_model_id)
        if primary is None:
            raise AppError(
                "AI_ROUTING_PRIMARY_MODEL_UNAVAILABLE",
                "The primary embedding model is disabled or does not support this task.",
                503,
            )

        targets: list[tuple[str, str]] = []
        for model_id in ordered_ids:
            model = models_by_id.get(model_id)
            if model is None:
                continue
            if (
                model.provider_key != "gemini"
                or (model.capabilities or {}).get("embedding_dimensions") != 768
            ):
                continue
            targets.append((model.provider_key, model.model_key))

        if not targets or targets[0] != (primary.provider_key, primary.model_key):
            raise AppError(
                "AI_ROUTING_PRIMARY_EMBEDDING_UNAVAILABLE",
                "The primary embedding model must be a configured Gemini model "
                "with 768 dimensions.",
                503,
            )
        return targets, str(policy.version)

    @staticmethod
    async def _embed(
        text: str,
        *,
        task_type: str = "RETRIEVAL_QUERY",
        db: AsyncSession | None = None,
        user_id: uuid.UUID | None = None,
        billing_task_type: str = "rag_query_embedding",
    ) -> list[float] | None:
        """Embed one text and optionally persist provider usage for its owner."""
        try:
            results = await KnowledgeService._embed_batch(
                [text],
                task_type=task_type,
                db=db,
                user_id=user_id,
                billing_task_type=billing_task_type,
            )
        except EmbeddingQuotaExceededError:
            logging.getLogger(__name__).warning(
                "Embedding quota is exhausted; skipping note-context retrieval for this request."
            )
            return None
        return results[0]

    @staticmethod
    async def _embed_batch(
        texts: list[str],
        *,
        task_type: str = "RETRIEVAL_DOCUMENT",
        db: AsyncSession | None = None,
        user_id: uuid.UUID | None = None,
        billing_task_type: str = "note_embedding",
        operation_id: uuid.UUID | None = None,
        billing_scope: str = "user",
    ) -> list[list[float] | None]:
        """
        Embed batches through the configured task policy, recording every provider attempt.

        The vector store is fixed at 768 dimensions. Until other embedding adapters are
        implemented, policy routing accepts only compatible Gemini embedding models.
        """
        log = logging.getLogger(__name__)
        out: list[list[float] | None] = [None] * len(texts)
        if not texts:
            return out

        api_key = settings.embedding_api_key or settings.gemini_api_key
        if not api_key:
            if settings.ai_model_routing_enabled and user_id is not None and db is not None:
                raise AppError(
                    "AI_EMBEDDING_PROVIDER_UNAVAILABLE",
                    "The configured embedding provider credentials are unavailable.",
                    503,
                )
            return out

        try:
            import google.genai as genai  # type: ignore[import-untyped]
            from google.genai import types as genai_types  # type: ignore[import-untyped]
        except ModuleNotFoundError:
            log.warning("google-genai not installed; skipping embeddings.")
            return out

        usage_operation_id = operation_id or uuid.uuid4()
        targets: list[tuple[str, str]] = [("gemini", settings.embedding_model)]
        routing_policy_version: str | None = None
        if db is not None and user_id is not None:
            targets, routing_policy_version = await KnowledgeService._resolve_embedding_targets(
                db,
                user_id=user_id,
                billing_task_type=billing_task_type,
            )

        client = genai.Client(api_key=api_key)
        config = genai_types.EmbedContentConfig(
            task_type=task_type,
            output_dimensionality=768,
        )

        reservation = None
        if db is not None and user_id is not None:
            from api.services.ai_credit_billing_service import AICreditBillingService

            reservation = await AICreditBillingService(db).reserve(
                user_id=user_id,
                operation_id=usage_operation_id,
                task_type=billing_task_type,
                provider_models=targets,
                prompt_text="\n".join(texts),
            )
        call_index = 0
        quota_exhausted = False

        for start in range(0, len(texts), _EMBED_BATCH_SIZE):
            if quota_exhausted:
                break
            batch = texts[start : start + _EMBED_BATCH_SIZE]
            batch_succeeded = False
            batch_quota_failures = 0

            for provider_key, model_key in targets:
                provider_started_at = time.perf_counter()
                try:
                    response = await client.aio.models.embed_content(
                        model=model_key,
                        contents=batch,
                        config=config,
                    )
                    raw_embeddings = response.embeddings or []
                    vectors: list[list[float] | None] = [
                        list(item.values) if item.values is not None else None
                        for item in raw_embeddings
                    ]
                    if len(vectors) != len(batch) or any(
                        vector is None or len(vector) != 768 for vector in vectors
                    ):
                        raise ValueError(
                            "Embedding response did not contain 768-dimensional vectors."
                        )

                    if db is not None and (user_id is not None or billing_scope == "platform"):
                        from api.db.session import set_rls_user_context
                        from api.services.ai_usage_service import AIUsageService

                        if user_id is not None:
                            await set_rls_user_context(db, user_id)
                        usage_metadata = getattr(response, "usage_metadata", None)
                        raw_usage = {
                            field: int(value)
                            for field in ("prompt_token_count", "total_token_count")
                            if (value := getattr(usage_metadata, field, None)) is not None
                        }
                        if not raw_usage:
                            stat_tokens = sum(
                                int(
                                    getattr(getattr(item, "statistics", None), "token_count", 0)
                                    or 0
                                )
                                for item in raw_embeddings
                            )
                            if stat_tokens > 0:
                                raw_usage = {
                                    "prompt_token_count": stat_tokens,
                                    "total_token_count": stat_tokens,
                                }
                        estimated_tokens = max(1, sum(len(text) for text in batch) // 4)
                        await AIUsageService(db).record_provider_call(
                            operation_id=usage_operation_id,
                            provider_call_index=call_index,
                            user_id=user_id,
                            billing_scope=billing_scope,
                            task_type=billing_task_type,
                            provider_key=provider_key,
                            model_key=model_key,
                            raw_usage=raw_usage or None,
                            fallback_total_tokens=0 if raw_usage else estimated_tokens,
                            status="completed",
                            latency_ms=int((time.perf_counter() - provider_started_at) * 1000),
                            routing_policy_version=routing_policy_version,
                        )
                        await db.commit()

                    out[start : start + len(batch)] = [
                        vector for vector in vectors if vector is not None
                    ]
                    batch_succeeded = True
                    call_index += 1
                    break
                except Exception as exc:
                    if _is_embedding_quota_error(exc):
                        batch_quota_failures += 1
                    if db is not None and (user_id is not None or billing_scope == "platform"):
                        try:
                            from api.db.session import set_rls_user_context
                            from api.services.ai_usage_service import AIUsageService

                            await db.rollback()
                            if user_id is not None:
                                await set_rls_user_context(db, user_id)
                            await AIUsageService(db).record_provider_call(
                                operation_id=usage_operation_id,
                                provider_call_index=call_index,
                                user_id=user_id,
                                billing_scope=billing_scope,
                                task_type=billing_task_type,
                                provider_key=provider_key,
                                model_key=model_key,
                                raw_usage=None,
                                status="failed",
                                latency_ms=int((time.perf_counter() - provider_started_at) * 1000),
                                error_code="EMBEDDING_PROVIDER_ERROR",
                                routing_policy_version=routing_policy_version,
                            )
                            await db.commit()
                        except Exception:
                            log.exception("Could not persist failed embedding usage")
                    call_index += 1
                    log.warning(
                        "Embedding provider attempt failed provider=%s model=%s error=%s",
                        provider_key,
                        model_key,
                        str(exc)[:200],
                    )

            if not batch_succeeded and batch_quota_failures == len(targets):
                quota_exhausted = True

        if reservation is not None and db is not None and user_id is not None:
            from api.services.ai_credit_billing_service import AICreditBillingService

            await AICreditBillingService(db).settle_from_usage(
                user_id=user_id,
                operation_id=usage_operation_id,
            )

        if quota_exhausted:
            raise EmbeddingQuotaExceededError(
                "The embedding provider quota is exhausted. Retry after the quota resets "
                "or configure an API key with available quota."
            )
        return out

    async def _enqueue_ingest(
        self,
        *,
        note_id: uuid.UUID,
        user_id: uuid.UUID,
        storage_key: str,
        title: str,
        job_id_suffix: str | None = None,
    ) -> None:
        """Durably enqueue note ingestion; never run CPU-heavy parsing in the API process."""
        from arq import create_pool
        from arq.connections import RedisSettings

        payload = IngestDocumentPayload(
            note_id=note_id,
            user_id=user_id,
            storage_key=storage_key,
            title=title,
        )
        pool = None
        try:
            redis_url = settings.arq_redis_url or settings.redis_url
            pool = await create_pool(RedisSettings.from_dsn(redis_url))
            await pool.enqueue_job(
                "ingest_document",
                payload.model_dump(mode="json"),
                _job_id=(
                    f"note-ingest-{note_id}"
                    if job_id_suffix is None
                    else f"note-ingest-{note_id}-{job_id_suffix}"
                ),
            )
        except Exception as exc:
            logging.getLogger(__name__).exception(
                "Could not enqueue note ingestion note_id=%s", note_id
            )
            try:
                await self._repo.set_note_status(note_id=note_id, status="failed")
                await self._session.commit()
            except Exception:
                await self._session.rollback()
            raise ServiceUnavailableError(
                "Document processing is temporarily unavailable. Please retry the upload."
            ) from exc
        finally:
            if pool is not None:
                await pool.aclose()
