"""
Document ingestion Arq background task.

Pipeline:
  1. Download raw file from StorageAdapter
  2. Parse text (PDF → PyMuPDF; DOCX → python-docx; text/md → direct read)
  3. Chunk text (sliding window with overlap)
  4. Embed each chunk via Embedding API
  5. Bulk-insert NoteChunk rows with embeddings
  6. Update Note.status → 'ready' (or 'failed' on error)

All configuration from env — no hardcoded values.
"""

from __future__ import annotations

import logging
import re
import uuid
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)


async def ingest_document(ctx: dict[str, object], payload: dict[str, object]) -> None:
    """
    Arq task: ingest a document upload and store pgvector embeddings.

    Args:
        ctx:     Arq worker context (unused for now; reserved for shared resources).
        payload: Serialised IngestDocumentPayload dict.
    """
    from api.core.config import settings
    from api.db.models.knowledge import NoteChunk
    from api.db.repositories.knowledge_repository import KnowledgeRepository
    from api.db.session import async_session_factory, set_rls_user_context
    from api.schemas.knowledge import IngestDocumentPayload
    from api.services.knowledge_service import EmbeddingQuotaExceededError
    from api.storage.factory import get_storage_adapter

    job = IngestDocumentPayload.model_validate(payload)
    logger.info("ingest_document started note_id=%s", job.note_id)

    async with async_session_factory() as session:
        try:
            # A retry should move the note back to processing.
            async with session.begin():
                await set_rls_user_context(session, job.user_id)
                repo = KnowledgeRepository(session)
                await repo.set_note_status(note_id=job.note_id, status="processing")

            # 1. Download raw bytes
            storage = get_storage_adapter()
            raw: bytes = await _download(storage, job.storage_key)

            # 2. Parse text
            text = _parse_text(raw, storage_key=job.storage_key)
            if not text.strip():
                raise ValueError("Parsed document is empty")

            # 3. Chunk
            chunk_texts = _chunk_text(
                text,
                size=settings.document_chunk_size,
                overlap=settings.document_chunk_overlap,
            )

            # 4. Embed all chunks
            embeddings = await _embed_all(chunk_texts, settings=settings)
            if len(embeddings) != len(chunk_texts) or any(item is None for item in embeddings):
                raise RuntimeError(
                    "Embedding generation did not return a vector for every document chunk."
                )

            # 5. Bulk-insert chunks
            chunks = [
                NoteChunk(
                    id=uuid.uuid4(),
                    note_id=job.note_id,
                    user_id=job.user_id,
                    chunk_index=i,
                    content=text_chunk,
                    embedding=emb,
                )
                for i, (text_chunk, emb) in enumerate(zip(chunk_texts, embeddings, strict=True))
            ]

            async with session.begin():
                await set_rls_user_context(session, job.user_id)
                repo = KnowledgeRepository(session)
                # Make retries idempotent if an earlier attempt partially completed.
                await repo.delete_note_chunks(note_id=job.note_id)
                await repo.bulk_insert_chunks(chunks)
                await repo.set_note_status(
                    note_id=job.note_id,
                    status="ready",
                    summary=_make_summary(text),
                )

            logger.info("ingest_document completed note_id=%s chunks=%d", job.note_id, len(chunks))

        except Exception as exc:
            logger.exception("ingest_document failed note_id=%s", job.note_id)
            try:
                async with session.begin():
                    await set_rls_user_context(session, job.user_id)
                    repo = KnowledgeRepository(session)
                    await repo.set_note_status(note_id=job.note_id, status="failed")
            except Exception:
                logger.exception(
                    "Could not persist failed note status note_id=%s",
                    job.note_id,
                )

            if isinstance(exc, EmbeddingQuotaExceededError):
                # Quota exhaustion is not transient at the job level. Avoid three
                # identical provider calls; leave the note failed and user-retryable.
                logger.error(
                    "Note ingestion stopped without retry because embedding quota is exhausted "
                    "note_id=%s",
                    job.note_id,
                )
                return

            # Let Arq retry transient storage, database, and provider failures.
            raise


# ---------------------------------------------------------------------------
async def ingest_global_resource(ctx: dict[str, object], payload: dict[str, object]) -> None:
    """Index a catalogue resource into GlobalNoteChunk for curriculum RAG."""
    from sqlalchemy import delete

    from api.core.config import settings
    from api.db.models.knowledge import GlobalNote, GlobalNoteChunk
    from api.db.session import async_session_factory
    from api.services.knowledge_service import EmbeddingQuotaExceededError
    from api.storage.factory import get_storage_adapter

    try:
        resource_id = uuid.UUID(str(payload["resource_id"]))
    except (KeyError, ValueError, TypeError) as exc:
        raise ValueError("Invalid global resource ingestion payload.") from exc

    async with async_session_factory() as session:
        try:
            async with session.begin():
                resource = await session.get(GlobalNote, resource_id)
                if resource is None:
                    logger.info("Global resource deleted before ingestion id=%s", resource_id)
                    return
                metadata = dict(resource.metadata_ or {})
                metadata["_ingestion_status"] = "processing"
                metadata.pop("_ingestion_error", None)
                resource.metadata_ = metadata
                storage_key = resource.storage_key

            if not storage_key:
                raise ValueError("Global resource has no storage key.")

            raw = await _download(get_storage_adapter(), storage_key)
            text = _parse_text(raw, storage_key=storage_key)
            if not text.strip():
                raise ValueError("Parsed global resource is empty.")

            chunk_texts = _chunk_text(
                text,
                size=settings.document_chunk_size,
                overlap=settings.document_chunk_overlap,
            )
            embeddings = await _embed_all(chunk_texts, settings=settings)
            if len(embeddings) != len(chunk_texts) or any(item is None for item in embeddings):
                raise RuntimeError("Embedding generation did not return every resource chunk.")

            chunks = [
                GlobalNoteChunk(
                    id=uuid.uuid4(),
                    global_note_id=resource_id,
                    chunk_index=index,
                    content=chunk_text,
                    embedding=embedding,
                )
                for index, (chunk_text, embedding) in enumerate(
                    zip(chunk_texts, embeddings, strict=True)
                )
            ]

            async with session.begin():
                resource = await session.get(GlobalNote, resource_id)
                if resource is None:
                    return
                await session.execute(
                    delete(GlobalNoteChunk).where(GlobalNoteChunk.global_note_id == resource_id)
                )
                session.add_all(chunks)
                metadata = dict(resource.metadata_ or {})
                metadata["_ingestion_status"] = "ready"
                metadata.pop("_ingestion_error", None)
                resource.metadata_ = metadata

            logger.info("Global resource indexed id=%s chunks=%d", resource_id, len(chunks))
        except Exception as exc:
            logger.exception("Global resource ingestion failed id=%s", resource_id)
            try:
                async with session.begin():
                    resource = await session.get(GlobalNote, resource_id)
                    if resource is not None:
                        metadata = dict(resource.metadata_ or {})
                        metadata["_ingestion_status"] = "failed"
                        metadata["_ingestion_error"] = str(exc)[:500]
                        resource.metadata_ = metadata
            except Exception:
                logger.exception(
                    "Could not persist failed global resource status id=%s", resource_id
                )

            if isinstance(exc, EmbeddingQuotaExceededError):
                return
            raise


# Helpers
# ---------------------------------------------------------------------------


async def _download(storage: object, key: str) -> bytes:  # type: ignore[return]
    """Download file bytes from the StorageAdapter."""
    # StorageAdapter protocol has get_signed_url; we need raw bytes.
    # For S3/MinIO we do a direct GetObject; for Supabase we download via SDK.
    from api.core.config import settings as cfg
    from api.storage.adapters.s3 import S3StorageAdapter
    from api.storage.adapters.supabase import SupabaseStorageAdapter

    provider = (cfg.storage_provider or "supabase").lower()
    if provider == "s3":
        s3: S3StorageAdapter = storage  # type: ignore[assignment]
        async with s3._client() as client:  # type: ignore[attr-defined]
            response = await client.get_object(Bucket=cfg.s3_bucket, Key=key)  # type: ignore[union-attr]
            body = response["Body"]
            return await body.read()  # type: ignore[no-any-return]

    if provider == "supabase":
        sup: SupabaseStorageAdapter = storage  # type: ignore[assignment]
        import anyio

        client: Any = sup._get_client()  # type: ignore[attr-defined]
        data: bytes = await anyio.to_thread.run_sync(
            lambda: client.storage.from_(cfg.s3_bucket).download(key)
        )
        return data

    raise ValueError(f"Unsupported storage provider for download: {provider!r}")


def _parse_text(raw: bytes, *, storage_key: str) -> str:
    """
    Extract plain text or AI-described visual notes from raw bytes.
    Images (PNG, JPG, WEBP) are sent to the AI vision model to extract
    and transcribe academic notes, equations, diagrams, and formulas directly.
    """
    key_lower = storage_key.lower()

    # Image attachments: use Gemini / Multimodal AI vision directly
    if any(key_lower.endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".webp")):
        try:
            from api.core.config import settings

            api_key = settings.gemini_api_key
            if api_key:
                import google.genai as genai  # type: ignore[import-untyped]
                from google.genai import types as gtypes  # type: ignore[import-untyped]

                client = genai.Client(api_key=api_key)
                mime = "image/png" if key_lower.endswith(".png") else "image/jpeg"
                if key_lower.endswith(".webp"):
                    mime = "image/webp"

                part = gtypes.Part.from_bytes(data=raw, mime_type=mime)
                prompt = (
                    "You are an academic study assistant. Transcribe and extract all "
                    "study notes, questions, diagrams, mathematical formulas, and concepts "
                    "from this student note image accurately into markdown text."
                )
                resp = client.models.generate_content(
                    model=settings.gemini_model,
                    contents=[part, prompt],
                )
                if resp.text:
                    return resp.text.strip()
        except Exception as exc:
            logger.warning("AI vision analysis failed for note image: %s", exc)

    # PDF attachments: extract text page by page
    if key_lower.endswith(".pdf"):
        try:
            import fitz  # type: ignore[import-untyped]  # PyMuPDF
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "PDF extraction is unavailable because PyMuPDF is not installed. "
                "Check the API service build dependencies."
            ) from exc

        doc = fitz.open(stream=raw, filetype="pdf")
        try:
            pages = []
            for idx in range(len(doc)):
                page = doc[idx]
                pages.append(f"[PDF page {idx + 1}]\n{page.get_text()}")

            return "\n\n".join(pages)
        finally:
            doc.close()

    # DOCX attachments: extract paragraph text
    if key_lower.endswith(".docx"):
        try:
            import io

            from docx import Document  # type: ignore[import-untyped]

            doc = Document(io.BytesIO(raw))
            return "\n".join(p.text for p in doc.paragraphs)
        except ModuleNotFoundError:
            logger.warning("python-docx not installed; falling back to raw UTF-8 decode")

    # Fallback: treat as UTF-8 text (txt, md, etc.)
    return raw.decode("utf-8", errors="replace")


def _chunk_text(text: str, *, size: int, overlap: int) -> list[str]:
    """Split text into bounded, overlapping chunks while preserving paragraphs."""
    if not text.strip():
        return []
    if size <= 0:
        return [text.strip()]

    overlap = max(0, min(overlap, size // 3))
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", normalized) if part.strip()]
    chunks: list[str] = []
    current = ""

    def append_long_paragraph(paragraph: str) -> None:
        start = 0
        while start < len(paragraph):
            end = min(start + size, len(paragraph))
            if end < len(paragraph):
                boundary = paragraph.rfind(" ", start + size // 2, end)
                if boundary > start:
                    end = boundary
            piece = paragraph[start:end].strip()
            if piece:
                chunks.append(piece)
            if end >= len(paragraph):
                break
            next_start = max(start + 1, end - overlap)
            # Avoid starting the next chunk in the middle of a word.
            space = paragraph.find(" ", next_start, min(next_start + 40, len(paragraph)))
            start = space + 1 if space >= 0 else next_start

    for paragraph in paragraphs:
        if len(paragraph) > size:
            if current:
                chunks.append(current.strip())
                current = ""
            append_long_paragraph(paragraph)
            continue

        candidate = f"{current}\n\n{paragraph}" if current else paragraph
        if len(candidate) <= size:
            current = candidate
            continue

        if current:
            chunks.append(current.strip())
            tail = current[-overlap:].lstrip() if overlap else ""
            current = f"{tail}\n\n{paragraph}" if tail else paragraph
        else:
            current = paragraph

    if current.strip():
        chunks.append(current.strip())

    return chunks


async def _embed_all(texts: list[str], *, settings: object) -> list[list[float] | None]:
    """
    Generate embeddings for all text chunks in batches.

    Returns a parallel list; None entries mean the embedding failed or was skipped.
    """
    from api.services.knowledge_service import KnowledgeService

    return await KnowledgeService._embed_batch(texts, task_type="RETRIEVAL_DOCUMENT")


def _make_summary(text: str, max_chars: int = 400) -> str:
    """Generate a short summary from the first *max_chars* characters."""
    snippet = text[:max_chars].strip()
    if len(text) > max_chars:
        snippet += "…"
    return snippet
