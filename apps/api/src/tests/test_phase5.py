"""
Unit tests for Phase 5 — Storage adapters, KnowledgeService, Notes API, and RAG retrieval.

All external dependencies (storage backends, google-genai, Arq Redis) are mocked.
"""

from __future__ import annotations

import io
import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.provisioning import AuthenticatedPrincipal
from api.main import app
from api.schemas.knowledge import (
    NoteListResponse,
    NoteResponse,
    NoteUploadResponse,
)
from api.storage.base import StoredObject

USER_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")
NOTE_ID = uuid.UUID("33333333-3333-3333-3333-333333333333")
_NOW = datetime.now(UTC)

_PRINCIPAL = AuthenticatedPrincipal(
    user_id=USER_ID, email="test@gilaniai.com", roles=("student",), status="active"
)

_NOTE_RESP = NoteResponse(
    id=NOTE_ID,
    title="Physics_Chapter_1.pdf",
    status="ready",
    summary="Notes on Newtonian mechanics and conservation laws.",
    created_at=_NOW,
    updated_at=_NOW,
)


def _make_client() -> TestClient:
    from api.auth.dependencies import get_current_principal
    from api.core.dependencies import get_db

    async def _stub_db():
        session = MagicMock(spec=AsyncSession)
        session.commit = AsyncMock()
        session.flush = AsyncMock()
        session.add = MagicMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_result.scalars.return_value.all.return_value = []
        session.execute = AsyncMock(return_value=mock_result)
        yield session

    app.dependency_overrides = {
        get_db: _stub_db,
        get_current_principal: lambda: _PRINCIPAL,
    }
    return TestClient(app, raise_server_exceptions=False)


# ===========================================================================
# 1. Storage Adapter Factory & Protocol Tests
# ===========================================================================


class TestStorageAdapters:
    def test_factory_returns_supabase_adapter_by_default(self):
        from api.storage.adapters.supabase import SupabaseStorageAdapter
        from api.storage.factory import get_storage_adapter

        get_storage_adapter.cache_clear()
        with patch("api.storage.factory.settings.storage_provider", "supabase"):
            adapter = get_storage_adapter()
            assert isinstance(adapter, SupabaseStorageAdapter)

    def test_factory_returns_s3_adapter_when_configured(self):
        from api.storage.adapters.s3 import S3StorageAdapter
        from api.storage.factory import get_storage_adapter

        get_storage_adapter.cache_clear()
        with patch("api.storage.factory.settings.storage_provider", "s3"):
            adapter = get_storage_adapter()
            assert isinstance(adapter, S3StorageAdapter)

    def test_factory_raises_value_error_for_unknown_provider(self):
        from api.storage.factory import get_storage_adapter

        get_storage_adapter.cache_clear()
        with patch("api.storage.factory.settings.storage_provider", "unsupported_cloud"):
            with pytest.raises(ValueError, match="Unknown STORAGE_PROVIDER"):
                get_storage_adapter()

    @pytest.mark.asyncio
    async def test_s3_adapter_put_object_calls_client(self):
        from api.storage.adapters.s3 import S3StorageAdapter

        adapter = S3StorageAdapter()
        mock_client = AsyncMock()
        mock_client.put_object = AsyncMock()

        from contextlib import asynccontextmanager

        @asynccontextmanager
        async def _mock_client_ctx():
            yield mock_client

        with patch.object(adapter, "_client", _mock_client_ctx):
            result = await adapter.put_object(
                key="test/doc.pdf",
                data=b"%PDF-1.4 test",
                content_type="application/pdf",
            )

        assert isinstance(result, StoredObject)
        assert result.key == "test/doc.pdf"
        assert result.content_type == "application/pdf"
        assert result.size_bytes == len(b"%PDF-1.4 test")
        mock_client.put_object.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_s3_adapter_get_signed_url(self):
        from api.storage.adapters.s3 import S3StorageAdapter

        adapter = S3StorageAdapter()
        mock_client = AsyncMock()
        mock_client.generate_presigned_url = AsyncMock(return_value="https://s3.example.com/signed")

        from contextlib import asynccontextmanager

        @asynccontextmanager
        async def _mock_client_ctx():
            yield mock_client

        with patch.object(adapter, "_client", _mock_client_ctx):
            url = await adapter.get_signed_url(key="test/doc.pdf", expires_in_seconds=600)

        assert url == "https://s3.example.com/signed"
        mock_client.generate_presigned_url.assert_awaited_once_with(
            "get_object",
            Params={"Bucket": adapter._bucket, "Key": "test/doc.pdf"},
            ExpiresIn=600,
        )


# ===========================================================================
# 2. KnowledgeService & RAG Retrieval Tests
# ===========================================================================


class TestKnowledgeService:
    @pytest.mark.asyncio
    async def test_retrieve_context_returns_empty_when_no_api_key(self):
        from api.services.knowledge_service import KnowledgeService

        mock_session = MagicMock(spec=AsyncSession)
        svc = KnowledgeService(mock_session)

        with (
            patch("api.services.knowledge_service.settings.embedding_api_key", ""),
            patch("api.services.knowledge_service.settings.gemini_api_key", ""),
            patch.object(svc._repo, "list_notes", AsyncMock(return_value=([], 0))),
        ):
            ctx = await svc.retrieve_context(user_id=USER_ID, query="mechanics")
            assert ctx.chunks == []
            assert ctx.formatted == ""

    @pytest.mark.asyncio
    async def test_retrieve_context_formats_matching_chunks(self):
        from api.db.models.knowledge import NoteChunk
        from api.services.knowledge_service import KnowledgeService

        mock_session = MagicMock(spec=AsyncSession)
        svc = KnowledgeService(mock_session)

        chunk1 = MagicMock(spec=NoteChunk)
        chunk1.id = uuid.uuid4()
        chunk1.note_id = NOTE_ID
        chunk1.content = "Newton's second law is F = ma."
        chunk1.chunk_index = 0

        chunk2 = MagicMock(spec=NoteChunk)
        chunk2.id = uuid.uuid4()
        chunk2.note_id = NOTE_ID
        chunk2.content = "Conservation of momentum applies in closed systems."
        chunk2.chunk_index = 1

        with (
            patch.object(svc, "_embed", AsyncMock(return_value=[0.1] * 768)),
            patch.object(svc._repo, "list_notes", AsyncMock(return_value=([], 0))),
            patch.object(
                svc._vector_repo,
                "search_user_note_chunks_with_sources",
                AsyncMock(
                    return_value=[
                        (chunk1, 0.92, "Physics notes"),
                        (chunk2, 0.85, "Physics notes"),
                    ]
                ),
            ),
        ):
            ctx = await svc.retrieve_context(user_id=USER_ID, query="Newton laws")

        assert len(ctx.chunks) == 2
        assert "Newton's second law" in ctx.formatted
        assert "Conservation of momentum" in ctx.formatted
        assert "---" in ctx.formatted
        assert [item.citation_id for item in ctx.citations] == ["P1", "P2"]
        assert ctx.citations[0].title == "Physics notes"

    @pytest.mark.asyncio
    async def test_retrieve_context_includes_referenced_note_chunks_without_embedding(self):
        from api.db.models.knowledge import Note, NoteChunk
        from api.services.knowledge_service import KnowledgeService

        mock_session = MagicMock(spec=AsyncSession)
        svc = KnowledgeService(mock_session)

        note = MagicMock(spec=Note)
        note.id = NOTE_ID
        note.title = "Organic Chemistry Week 3"

        chunk1 = MagicMock(spec=NoteChunk)
        chunk1.id = uuid.uuid4()
        chunk1.note_id = NOTE_ID
        chunk1.content = "Alkanes have the general formula CnH2n+2."
        chunk1.chunk_index = 0

        with (
            patch.object(svc, "_embed", AsyncMock(return_value=None)),
            patch.object(svc._repo, "list_notes", AsyncMock(return_value=([note], 1))),
            patch.object(svc._repo, "get_chunks_for_note", AsyncMock(return_value=[chunk1])),
        ):
            ctx = await svc.retrieve_context(
                user_id=USER_ID,
                query='Explain key concepts from my note: "Organic Chemistry Week 3"',
            )

        assert len(ctx.chunks) == 1
        assert "CnH2n+2" in ctx.formatted
        assert ctx.citations[0].title == "Organic Chemistry Week 3"

    @pytest.mark.asyncio
    async def test_get_note_stitches_full_chunk_content(self):
        from datetime import UTC, datetime

        from api.db.models.knowledge import Note, NoteChunk
        from api.services.knowledge_service import KnowledgeService

        mock_session = MagicMock(spec=AsyncSession)
        svc = KnowledgeService(mock_session)

        now = datetime.now(UTC)
        note = Note(
            id=NOTE_ID,
            user_id=USER_ID,
            title="Full Chemistry Note",
            storage_key="notes/test.pdf",
            status="ready",
            summary="Part 1 intro…",
            created_at=now,
            updated_at=now,
        )
        chunk1 = MagicMock(spec=NoteChunk)
        chunk1.content = "Part 1 intro with complete definitions of acids and bases."
        chunk2 = MagicMock(spec=NoteChunk)
        chunk2.content = "definitions of acids and bases.\n\nPart 2 covers pH calculations."

        with (
            patch.object(svc._repo, "get_note", AsyncMock(return_value=note)),
            patch.object(
                svc._repo,
                "get_chunks_for_note",
                AsyncMock(return_value=[chunk1, chunk2]),
            ),
        ):
            res = await svc.get_note(note_id=NOTE_ID, user_id=USER_ID)

        assert res.summary == "Part 1 intro…"
        assert res.content is not None
        assert "Part 1 intro with complete definitions of acids and bases." in res.content
        assert "Part 2 covers pH calculations." in res.content
        assert res.content.count("definitions of acids and bases.") == 1

    @pytest.mark.asyncio
    async def test_upload_note_rejects_oversized_file(self):
        from api.core.errors import AppError
        from api.services.knowledge_service import KnowledgeService

        mock_session = MagicMock(spec=AsyncSession)
        svc = KnowledgeService(mock_session)

        with pytest.raises(AppError) as exc_info:
            await svc.upload_note(
                user_id=USER_ID,
                filename="huge.pdf",
                content_type="application/pdf",
                data=b"0" * (25 * 1024 * 1024),  # 25 MB > 20 MB default limit
            )
        assert exc_info.value.code == "UNPROCESSABLE_ENTITY"

    @pytest.mark.asyncio
    async def test_upload_note_rejects_unsupported_mime(self):
        from api.core.errors import AppError
        from api.services.knowledge_service import KnowledgeService

        mock_session = MagicMock(spec=AsyncSession)
        svc = KnowledgeService(mock_session)

        with pytest.raises(AppError) as exc_info:
            await svc.upload_note(
                user_id=USER_ID,
                filename="script.exe",
                content_type="application/x-msdownload",
                data=b"binary",
            )
        assert exc_info.value.code == "UNPROCESSABLE_ENTITY"


# ===========================================================================
# 3. Notes API Routes Tests
# ===========================================================================


class TestNotesApiRoutes:
    def test_upload_note_accepts_pdf_and_returns_202(self):
        client = _make_client()
        mock_upload_resp = NoteUploadResponse(
            note_id=NOTE_ID,
            title="Bio_Chapter_3.pdf",
            status="processing",
            message="Document accepted for processing.",
        )

        with patch(
            "api.api.v1.notes.KnowledgeService.upload_note",
            new_callable=AsyncMock,
            return_value=mock_upload_resp,
        ):
            fake_pdf = io.BytesIO(b"%PDF-1.4 sample content")
            resp = client.post(
                "/v1/notes/upload",
                headers={"Authorization": "Bearer tok"},
                files={"file": ("Bio_Chapter_3.pdf", fake_pdf, "application/pdf")},
            )

        assert resp.status_code == 202
        body = resp.json()
        assert body["note_id"] == str(NOTE_ID)
        assert body["status"] == "processing"

    def test_upload_note_rejects_unsupported_file_type(self):
        client = _make_client()
        fake_exe = io.BytesIO(b"MZ\x90\x00")
        resp = client.post(
            "/v1/notes/upload",
            headers={"Authorization": "Bearer tok"},
            files={"file": ("malware.exe", fake_exe, "application/octet-stream")},
        )
        assert resp.status_code == 422
        body = resp.json()
        assert body["error"]["code"] == "UNPROCESSABLE_ENTITY"

    def test_upload_note_requires_auth(self):
        # Clear any dependency overrides from _make_client()
        app.dependency_overrides = {}
        client = TestClient(app, raise_server_exceptions=False)
        fake_pdf = io.BytesIO(b"%PDF-1.4 sample")
        resp = client.post(
            "/v1/notes/upload",
            files={"file": ("test.pdf", fake_pdf, "application/pdf")},
        )
        assert resp.status_code == 401
        assert resp.json()["error"]["code"] == "UNAUTHORIZED"

    def test_list_notes_returns_paginated_list(self):
        client = _make_client()
        mock_list_resp = NoteListResponse(
            items=[_NOTE_RESP],
            total=1,
            limit=20,
            offset=0,
        )

        with patch(
            "api.api.v1.notes.KnowledgeService.list_notes",
            new_callable=AsyncMock,
            return_value=mock_list_resp,
        ):
            resp = client.get("/v1/notes", headers={"Authorization": "Bearer tok"})

        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 1
        assert len(body["items"]) == 1
        assert body["items"][0]["id"] == str(NOTE_ID)
        assert body["items"][0]["title"] == "Physics_Chapter_1.pdf"

    def test_get_single_note_returns_200(self):
        client = _make_client()

        with patch(
            "api.api.v1.notes.KnowledgeService.get_note",
            new_callable=AsyncMock,
            return_value=_NOTE_RESP,
        ):
            resp = client.get(f"/v1/notes/{NOTE_ID}", headers={"Authorization": "Bearer tok"})

        assert resp.status_code == 200
        body = resp.json()
        assert body["id"] == str(NOTE_ID)
        assert body["status"] == "ready"
        assert "Newtonian mechanics" in body["summary"]

    def test_get_single_note_not_found_returns_404(self):
        from api.core.errors import NotFoundError

        client = _make_client()

        with patch(
            "api.api.v1.notes.KnowledgeService.get_note",
            new_callable=AsyncMock,
            side_effect=NotFoundError("Note not found"),
        ):
            resp = client.get(f"/v1/notes/{NOTE_ID}", headers={"Authorization": "Bearer tok"})

        assert resp.status_code == 404
        assert resp.json()["error"]["code"] == "RESOURCE_NOT_FOUND"


# ===========================================================================
# 4. Text Chunking & Parsing Utility Tests
# ===========================================================================


class TestDocumentIngestUtilities:
    def test_chunk_text_creates_overlapping_chunks(self):
        from api.jobs.tasks.document_ingest import _chunk_text

        text = "A" * 1500
        chunks = _chunk_text(text, size=800, overlap=100)

        assert len(chunks) >= 2
        assert all(len(c) <= 800 for c in chunks)

    def test_chunk_text_handles_short_text(self):
        from api.jobs.tasks.document_ingest import _chunk_text

        text = "Short text under chunk size."
        chunks = _chunk_text(text, size=800, overlap=100)
        assert len(chunks) == 1
        assert chunks[0] == text

    def test_chunk_text_preserves_paragraph_boundaries(self):
        from api.jobs.tasks.document_ingest import _chunk_text

        text = "First paragraph.\n\nSecond paragraph.\n\nThird paragraph."
        chunks = _chunk_text(text, size=35, overlap=5)
        assert len(chunks) >= 2
        assert all(len(chunk) <= 35 for chunk in chunks)
        assert any("First paragraph." in chunk for chunk in chunks)
        assert any("Second paragraph." in chunk for chunk in chunks)

    def test_parse_text_handles_plain_utf8(self):
        from api.jobs.tasks.document_ingest import _parse_text

        raw = b"Hello from plain text document."
        parsed = _parse_text(raw, storage_key="notes/user/test.txt")
        assert parsed == "Hello from plain text document."

    def test_make_summary_truncates_long_text(self):
        from api.jobs.tasks.document_ingest import _make_summary

        long_text = "Word " * 200
        summary = _make_summary(long_text, max_chars=100)
        assert len(summary) <= 102  # 100 chars + "…"
        assert summary.endswith("…")


@pytest.mark.asyncio
async def test_retry_note_uses_a_fresh_background_job_id():
    from types import SimpleNamespace

    from api.services.knowledge_service import KnowledgeService

    now = datetime.now(UTC)
    note = SimpleNamespace(
        id=NOTE_ID,
        user_id=USER_ID,
        title="lesson.pdf",
        storage_key="notes/test/lesson.pdf",
        status="failed",
        summary=None,
        created_at=now,
        updated_at=now,
    )
    service = KnowledgeService(MagicMock(spec=AsyncSession))
    enqueue_mock = AsyncMock()
    with (
        patch.object(service._repo, "get_note", new=AsyncMock(return_value=note)),
        patch.object(service._repo, "delete_note_chunks", new=AsyncMock()),
        patch.object(service._repo, "set_note_status", new=AsyncMock()),
        patch.object(service._session, "commit", new=AsyncMock()),
        patch.object(service, "_enqueue_ingest", new=enqueue_mock),
    ):
        result = await service.retry_note(note_id=NOTE_ID, user_id=USER_ID)

    assert result.id == NOTE_ID
    enqueue_mock.assert_awaited_once()
    assert enqueue_mock.await_args is not None
    assert enqueue_mock.await_args.kwargs["job_id_suffix"]


@pytest.mark.asyncio
async def test_enqueue_ingest_uses_durable_arq_job():
    from api.services.knowledge_service import KnowledgeService

    mock_session = MagicMock(spec=AsyncSession)
    service = KnowledgeService(mock_session)
    mock_pool = AsyncMock()
    mock_pool.enqueue_job = AsyncMock(return_value=MagicMock())
    mock_pool.aclose = AsyncMock()

    with patch("arq.create_pool", new_callable=AsyncMock, return_value=mock_pool):
        await service._enqueue_ingest(
            note_id=NOTE_ID,
            user_id=USER_ID,
            storage_key="notes/test/document.pdf",
            title="document.pdf",
        )

    mock_pool.enqueue_job.assert_awaited_once()
    # pyrefly: ignore[not-iterable]
    args, kwargs = mock_pool.enqueue_job.await_args
    assert args[0] == "ingest_document"
    assert args[1]["note_id"] == str(NOTE_ID)
    assert kwargs["_job_id"] == f"note-ingest-{NOTE_ID}"
    mock_pool.aclose.assert_awaited_once()


@pytest.mark.asyncio
async def test_enqueue_ingest_marks_note_failed_when_redis_is_unavailable():
    from api.core.errors import ServiceUnavailableError
    from api.services.knowledge_service import KnowledgeService

    mock_session = MagicMock(spec=AsyncSession)
    mock_session.commit = AsyncMock()
    mock_session.rollback = AsyncMock()
    service = KnowledgeService(mock_session)
    service._repo.set_note_status = AsyncMock()

    with patch("arq.create_pool", new_callable=AsyncMock, side_effect=OSError("Redis down")):
        with pytest.raises(ServiceUnavailableError):
            await service._enqueue_ingest(
                note_id=NOTE_ID,
                user_id=USER_ID,
                storage_key="notes/test/document.pdf",
                title="document.pdf",
            )

    service._repo.set_note_status.assert_awaited_once_with(note_id=NOTE_ID, status="failed")
    mock_session.commit.assert_awaited_once()


def test_arq_worker_registers_durable_background_tasks():
    from api.jobs.tasks.document_ingest import ingest_document, ingest_global_resource
    from api.jobs.tasks.thread_title import generate_thread_title_task
    from api.jobs.worker import WorkerSettings, dispatch_outbox_task, fail_stale_note_ingestions

    assert ingest_document in WorkerSettings.functions
    assert ingest_global_resource in WorkerSettings.functions
    assert fail_stale_note_ingestions in WorkerSettings.functions
    assert dispatch_outbox_task in WorkerSettings.functions
    assert generate_thread_title_task in WorkerSettings.functions
    assert WorkerSettings.cron_jobs


def test_render_runs_api_and_arq_worker_on_starter_web_service():
    from pathlib import Path

    render_config = Path(__file__).resolve().parents[4] / "render.yaml"
    content = render_config.read_text()

    assert "type: web" in content
    assert "plan: starter" in content
    assert "api.run_services" in content
    assert "type: worker" not in content
    assert "0.5c-512mb" not in content


def test_free_service_supervisor_uses_arq_and_uvicorn():
    from pathlib import Path

    from api.run_services import _worker_executable

    assert Path(_worker_executable()).name == "arq"


def test_embedding_quota_errors_are_classified_without_swallowing_network_errors():
    from api.services.knowledge_service import _is_embedding_quota_error

    class QuotaExceededError(Exception):
        code = 429
        status = "RESOURCE_EXHAUSTED"

    assert _is_embedding_quota_error(QuotaExceededError("429 RESOURCE_EXHAUSTED: quota exceeded"))
    assert not _is_embedding_quota_error(TimeoutError("embedding request timed out"))
    assert not _is_embedding_quota_error(Exception("429 rate limit exceeded"))


def test_pdf_parser_uses_pymupdf_and_closes_the_document(monkeypatch):
    import sys
    from types import SimpleNamespace

    from api.jobs.tasks.document_ingest import _parse_text

    class FakePage:
        def get_text(self):
            return "Extracted PDF study notes"

    class FakeDocument(list):
        def __init__(self):
            super().__init__([FakePage()])
            self.closed = False

        def close(self):
            self.closed = True

    document = FakeDocument()
    fake_fitz = SimpleNamespace(open=lambda **kwargs: document)
    monkeypatch.setitem(sys.modules, "fitz", fake_fitz)

    parsed = _parse_text(b"%PDF-1.7", storage_key="notes/test/lesson.pdf")
    assert parsed == "[PDF page 1]\nExtracted PDF study notes"
    assert document.closed


@pytest.mark.asyncio
async def test_upload_note_rejects_mismatched_filename_extension():
    from api.core.errors import AppError
    from api.services.knowledge_service import KnowledgeService

    service = KnowledgeService(MagicMock(spec=AsyncSession))
    with pytest.raises(AppError, match="extension does not match"):
        await service.upload_note(
            user_id=USER_ID,
            filename="lesson.txt",
            content_type="application/pdf",
            data=b"%PDF-1.7 valid signature",
        )


def test_oversized_note_upload_refunds_consumed_quota(monkeypatch):
    client = _make_client()
    limiter = MagicMock()
    limiter.check_and_consume = AsyncMock()
    limiter.refund = AsyncMock()

    with (
        patch("api.api.v1.notes.RateLimiterService", return_value=limiter),
        patch(
            "api.api.v1.notes.resolve_user_plan_key",
            new_callable=AsyncMock,
            return_value="free",
        ),
        patch("api.api.v1.notes.settings.note_max_upload_bytes", 8),
    ):
        response = client.post(
            "/v1/notes/upload",
            files={
                "file": ("large.pdf", io.BytesIO(b"%PDF-1.7 larger than limit"), "application/pdf")
            },
        )

    assert response.status_code == 413
    limiter.check_and_consume.assert_awaited_once()
    limiter.refund.assert_awaited_once_with(USER_ID, "notes")


@pytest.mark.asyncio
async def test_upload_note_rejects_invalid_docx_archive():
    from api.core.errors import AppError
    from api.services.knowledge_service import KnowledgeService

    service = KnowledgeService(MagicMock(spec=AsyncSession))
    with pytest.raises(AppError, match="valid Office document"):
        await service.upload_note(
            user_id=USER_ID,
            filename="lesson.docx",
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            data=b"PK\x03\x04not-a-real-docx",
        )


@pytest.mark.asyncio
async def test_upload_note_cleans_storage_when_database_persist_fails():
    from api.services.knowledge_service import KnowledgeService

    session = MagicMock(spec=AsyncSession)
    session.commit = AsyncMock(side_effect=RuntimeError("database unavailable"))
    session.rollback = AsyncMock()
    service = KnowledgeService(session)
    service._repo.create_note = AsyncMock()
    storage = MagicMock()
    storage.put_object = AsyncMock(
        return_value=StoredObject(
            key="notes/test/upload.pdf",
            content_type="application/pdf",
            size_bytes=20,
        )
    )
    storage.delete_object = AsyncMock()

    with patch("api.storage.factory.get_storage_adapter", return_value=storage):
        with pytest.raises(RuntimeError, match="database unavailable"):
            await service.upload_note(
                user_id=USER_ID,
                filename="lesson.pdf",
                content_type="application/pdf",
                data=b"%PDF-1.7 sample document",
            )

    session.rollback.assert_awaited_once()
    storage.delete_object.assert_awaited_once()


@pytest.mark.parametrize(
    ("source_class", "citation_id"),
    [("official_curriculum", "C1"), ("academic_source", "A1")],
)
@pytest.mark.asyncio
async def test_retrieve_context_returns_citable_curriculum_resource_metadata(
    source_class, citation_id
):
    from api.db.models.knowledge import GlobalNoteChunk
    from api.services.knowledge_service import KnowledgeService

    service = KnowledgeService(MagicMock(spec=AsyncSession))
    chunk = MagicMock(spec=GlobalNoteChunk)
    chunk.id = uuid.uuid4()
    chunk.global_note_id = uuid.uuid4()
    chunk.chunk_index = 3
    chunk.content = "[PDF page 12] Newton's second law relates force, mass and acceleration."
    source = {
        "title": "KCSE Physics Teacher Resource",
        "curriculum": "KCSE",
        "subject": "Physics",
        "level": "Form 3",
        "resource_type": "notes",
        "source_class": source_class,
        "academic_year": 2026,
        "language": "en",
        "source_url": "https://example.edu/resource",
        "source_attribution": "Approved learning resource",
        "jurisdiction": "Kenya",
        "awarding_body": "KNEC",
        "qualification": "KCSE",
        "pathway": "Science",
        "assessment_type": "Written examination",
        "learning_outcome": "Apply Newton's second law to calculate force.",
        "syllabus_edition": "2025",
        "effective_date": "2025-01-01",
        "license_name": "CC BY 4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
    }

    global_search_mock = AsyncMock(return_value=[(chunk, 0.91, source)])
    with (
        patch.object(service, "_embed", AsyncMock(return_value=[0.1] * 768)),
        patch.object(service._repo, "list_notes", AsyncMock(return_value=([], 0))),
        patch.object(
            service._vector_repo,
            "search_user_note_chunks_with_sources",
            AsyncMock(return_value=[]),
        ),
        patch.object(
            service._vector_repo,
            "search_global_note_chunks_with_sources",
            new=global_search_mock,
        ),
    ):
        context = await service.retrieve_context(
            user_id=USER_ID,
            query="Newton's second law",
            curriculum="KCSE",
            subject="Physics",
            level="Form 3",
        )

    global_search_mock.assert_awaited_once()
    assert global_search_mock.await_args is not None
    assert global_search_mock.await_args.kwargs["level"] == [
        "Form 3",
        "secondary",
        "high_school",
        "high school",
    ]
    assert f"[{citation_id}]" in context.formatted
    assert len(context.citations) == 1
    citation = context.citations[0]
    assert citation.title == "KCSE Physics Teacher Resource"
    assert citation.curriculum == "KCSE"
    assert citation.level == "Form 3"
    assert citation.resource_type == "notes"
    assert citation.source_class == source_class
    assert citation.jurisdiction == "Kenya"
    assert citation.awarding_body == "KNEC"
    assert citation.qualification == "KCSE"
    assert citation.pathway == "Science"
    assert citation.assessment_type == "Written examination"
    assert citation.learning_outcome == "Apply Newton's second law to calculate force."
    assert citation.syllabus_edition == "2025"
    assert citation.effective_date == "2025-01-01"
    assert "awarding body=KNEC" in context.formatted
    assert "qualification=KCSE" in context.formatted
    assert citation.academic_year == 2026
    assert citation.language == "en"
    assert citation.page_numbers == [12]
    assert citation.source_url == source["source_url"]
    assert citation.license_name == "CC BY 4.0"


@pytest.mark.asyncio
async def test_global_resource_ingestion_creates_citable_vector_chunks(monkeypatch):
    from contextlib import asynccontextmanager
    from types import SimpleNamespace

    from api.jobs.tasks import document_ingest

    resource = SimpleNamespace(storage_key="global-resources/test/lesson.pdf", metadata_={})

    class FakeSession:
        def __init__(self):
            self.chunks = []

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        @asynccontextmanager
        async def begin(self):
            yield

        async def get(self, model, resource_id):
            return resource

        async def execute(self, statement):
            return None

        async def commit(self):
            return None

        async def rollback(self):
            return None

        def add_all(self, chunks):
            self.chunks.extend(chunks)

    session = FakeSession()
    monkeypatch.setattr("api.db.session.async_session_factory", lambda: session)
    monkeypatch.setattr(document_ingest, "_download", AsyncMock(return_value=b"file"))
    monkeypatch.setattr(
        document_ingest, "_parse_text", lambda *args, **kwargs: "Verified source text"
    )
    monkeypatch.setattr(
        document_ingest, "_chunk_text", lambda *args, **kwargs: ["chunk one", "chunk two"]
    )
    monkeypatch.setattr(
        document_ingest,
        "_embed_all",
        AsyncMock(return_value=[[0.1] * 768, [0.2] * 768]),
    )
    monkeypatch.setattr("api.storage.factory.get_storage_adapter", lambda: object())

    await document_ingest.ingest_global_resource({}, {"resource_id": str(uuid.uuid4())})

    assert resource.metadata_["_ingestion_status"] == "ready"
    assert len(session.chunks) == 2
    assert all(chunk.global_note_id for chunk in session.chunks)


@pytest.mark.asyncio
async def test_global_resource_ingestion_marks_failures_for_admin_retry(monkeypatch):
    from contextlib import asynccontextmanager
    from types import SimpleNamespace

    from api.jobs.tasks import document_ingest

    resource = SimpleNamespace(storage_key="global-resources/test/lesson.pdf", metadata_={})

    class FakeSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        @asynccontextmanager
        async def begin(self):
            yield

        async def get(self, model, resource_id):
            return resource

        async def commit(self):
            return None

        async def rollback(self):
            return None

    session = FakeSession()
    monkeypatch.setattr("api.db.session.async_session_factory", lambda: session)

    async def fail_download(*args, **kwargs):
        raise RuntimeError("storage temporarily unavailable")

    monkeypatch.setattr(document_ingest, "_download", fail_download)
    monkeypatch.setattr("api.storage.factory.get_storage_adapter", lambda: object())

    with pytest.raises(RuntimeError, match="storage temporarily unavailable"):
        await document_ingest.ingest_global_resource({}, {"resource_id": str(uuid.uuid4())})

    assert resource.metadata_["_ingestion_status"] == "failed"
    assert "storage temporarily unavailable" in resource.metadata_["_ingestion_error"]
