"""
Unit tests for Phase 4 — threads, chat SSE pipeline, and prompt builder.

All DB and LLM provider calls are mocked; these tests validate route shapes,
SSE wire format, auth enforcement, error envelopes, and prompt-builder logic.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_redis
from api.main import app
from api.schemas.learning import (
    EscalationResponse,
    FeedbackResponse,
    MessageListResponse,
    MessageResponse,
    ThreadListResponse,
    ThreadResponse,
)

USER_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")
THREAD_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
MSG_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")
_NOW = datetime.now(UTC)

_PRINCIPAL = AuthenticatedPrincipal(
    user_id=USER_ID, email="test@gilaniai.com", roles=("student",), status="active"
)

_THREAD = ThreadResponse(
    id=THREAD_ID, user_id=USER_ID, title="Phase Test Thread", created_at=_NOW, updated_at=_NOW
)

_MSG = MessageResponse(
    id=MSG_ID,
    conversation_id=THREAD_ID,
    role="assistant",
    content="Here is your answer.",
    status="complete",
    feedback_rating=5,
    created_at=_NOW,
)


def _make_client(teacher_profile_status: str | None = None) -> TestClient:
    from api.auth.dependencies import get_current_principal
    from api.core.dependencies import get_db

    async def _stub_db():
        session = MagicMock(spec=AsyncSession)
        session.commit = AsyncMock()
        session.flush = AsyncMock()
        session.add = MagicMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = teacher_profile_status
        mock_result.scalars.return_value.all.return_value = []
        session.execute = AsyncMock(return_value=mock_result)
        yield session

    redis_client = MagicMock()
    lock = MagicMock()
    lock.acquire = AsyncMock(return_value=True)
    lock.owned = MagicMock(return_value=True)
    lock.release = AsyncMock()
    lock.extend = AsyncMock()
    redis_client.lock = MagicMock(return_value=lock)
    pipe = MagicMock()
    pipe.__aenter__.return_value = pipe
    pipe.__aexit__.return_value = False
    pipe.incrby = MagicMock()
    pipe.expire = MagicMock()
    pipe.execute = AsyncMock(return_value=[1, True])
    redis_client.pipeline = MagicMock(return_value=pipe)
    redis_client.decrby = AsyncMock(return_value=1)

    app.dependency_overrides = {
        get_db: _stub_db,
        get_current_principal: lambda: _PRINCIPAL,
        get_redis: lambda: redis_client,
    }
    return TestClient(app, raise_server_exceptions=False)


# ---------------------------------------------------------------------------
# Threads CRUD
# ---------------------------------------------------------------------------


class TestThreadsCrud:
    def test_list_threads_200(self):
        client = _make_client()
        with patch(
            "api.api.v1.threads.LearningService.list_threads",
            new_callable=AsyncMock,
            return_value=ThreadListResponse(threads=[_THREAD], total=1),
        ):
            resp = client.get("/v1/threads", headers={"Authorization": "Bearer tok"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 1
        assert body["threads"][0]["id"] == str(THREAD_ID)

    def test_create_thread_201(self):
        client = _make_client()
        with patch(
            "api.api.v1.threads.LearningService.create_thread",
            new_callable=AsyncMock,
            return_value=_THREAD,
        ):
            resp = client.post(
                "/v1/threads",
                headers={"Authorization": "Bearer tok"},
                json={"title": "Phase Test Thread", "subject": "Physics"},
            )
        assert resp.status_code == 201
        assert resp.json()["title"] == "Phase Test Thread"

    def test_get_thread_200(self):
        client = _make_client()
        with patch(
            "api.api.v1.threads.LearningService.get_thread",
            new_callable=AsyncMock,
            return_value=_THREAD,
        ):
            resp = client.get(f"/v1/threads/{THREAD_ID}", headers={"Authorization": "Bearer tok"})
        assert resp.status_code == 200
        assert resp.json()["id"] == str(THREAD_ID)

    def test_get_thread_not_found_returns_404_envelope(self):
        from api.core.errors import NotFoundError

        client = _make_client()
        with patch(
            "api.api.v1.threads.LearningService.get_thread",
            new_callable=AsyncMock,
            side_effect=NotFoundError("Thread not found."),
        ):
            resp = client.get(f"/v1/threads/{THREAD_ID}", headers={"Authorization": "Bearer tok"})
        assert resp.status_code == 404
        body = resp.json()
        assert "error" in body
        assert body["error"]["code"] == "RESOURCE_NOT_FOUND"

    def test_patch_thread_200(self):
        updated = _THREAD.model_copy(update={"title": "Renamed"})
        client = _make_client()
        with patch(
            "api.api.v1.threads.LearningService.update_thread",
            new_callable=AsyncMock,
            return_value=updated,
        ):
            resp = client.patch(
                f"/v1/threads/{THREAD_ID}",
                headers={"Authorization": "Bearer tok"},
                json={"title": "Renamed"},
            )
        assert resp.status_code == 200
        assert resp.json()["title"] == "Renamed"

    def test_delete_thread_204(self):
        client = _make_client()
        with patch(
            "api.api.v1.threads.LearningService.delete_thread",
            new_callable=AsyncMock,
            return_value=None,
        ):
            resp = client.delete(
                f"/v1/threads/{THREAD_ID}", headers={"Authorization": "Bearer tok"}
            )
        assert resp.status_code == 204

    def test_threads_requires_auth(self):
        from api.core.dependencies import get_db

        async def _stub_db():
            yield MagicMock(spec=AsyncSession)

        app.dependency_overrides = {get_db: _stub_db}
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/v1/threads")
        app.dependency_overrides = {}
        assert resp.status_code == 401


# ---------------------------------------------------------------------------
# Messages & Feedback
# ---------------------------------------------------------------------------


class TestMessagesAndFeedback:
    def test_list_messages_200(self):
        client = _make_client()
        with patch(
            "api.api.v1.threads.LearningService.list_messages",
            new_callable=AsyncMock,
            return_value=MessageListResponse(messages=[_MSG], total=1),
        ):
            resp = client.get(
                f"/v1/threads/{THREAD_ID}/messages",
                headers={"Authorization": "Bearer tok"},
            )
        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 1
        assert body["messages"][0]["role"] == "assistant"
        assert body["messages"][0]["feedback_rating"] == 5

    @pytest.mark.asyncio
    async def test_list_messages_hydrates_feedback_for_current_user(self):
        from api.services.learning_service import LearningService

        service = LearningService(MagicMock(spec=AsyncSession))
        service._repo.get_thread = AsyncMock(return_value=MagicMock())
        service._repo.list_messages = AsyncMock(return_value=[_MSG])
        service._repo.list_feedback_ratings = AsyncMock(return_value={MSG_ID: 5})
        service._repo.count_messages = AsyncMock(return_value=1)

        result = await service.list_messages(_PRINCIPAL, THREAD_ID)

        assert result.messages[0].feedback_rating == 5
        service._repo.list_feedback_ratings.assert_awaited_once_with(USER_ID, [MSG_ID])

    def test_submit_feedback_201(self):
        feedback = FeedbackResponse(
            id=uuid.uuid4(),
            message_id=MSG_ID,
            rating=5,
            comment="Great explanation!",
            created_at=_NOW,
        )
        client = _make_client()
        with patch(
            "api.api.v1.threads.LearningService.submit_feedback",
            new_callable=AsyncMock,
            return_value=feedback,
        ):
            resp = client.post(
                f"/v1/threads/{THREAD_ID}/messages/{MSG_ID}/feedback",
                headers={"Authorization": "Bearer tok"},
                json={"rating": 5, "comment": "Great explanation!"},
            )
        assert resp.status_code == 201
        assert resp.json()["rating"] == 5

    def test_feedback_rating_validation(self):
        """Rating outside 1-5 must return 422."""
        client = _make_client()
        resp = client.post(
            f"/v1/threads/{THREAD_ID}/messages/{MSG_ID}/feedback",
            headers={"Authorization": "Bearer tok"},
            json={"rating": 0},
        )
        assert resp.status_code == 422

    def test_escalate_thread_201(self):
        esc = EscalationResponse(
            id=uuid.uuid4(),
            conversation_id=THREAD_ID,
            status="open",
            reason="Student request",
            created_at=_NOW,
        )
        client = _make_client()
        with patch(
            "api.api.v1.threads.LearningService.create_escalation",
            new_callable=AsyncMock,
            return_value=esc,
        ):
            resp = client.post(
                f"/v1/threads/{THREAD_ID}/escalate",
                headers={"Authorization": "Bearer tok"},
                json={"reason": "Student request"},
            )
        assert resp.status_code == 201
        assert resp.json()["status"] == "open"


# ---------------------------------------------------------------------------
# Teacher lookup eligibility
# ---------------------------------------------------------------------------


class TestTeacherLookup:
    def test_lookup_rejects_unverified_teacher(self):
        from types import SimpleNamespace

        client = _make_client(teacher_profile_status="verified")
        user = SimpleNamespace(
            id=USER_ID,
            email="teacher@gilaniai.com",
            status="active",
            email_verified_at=None,
        )
        with patch("api.api.v1.teacher_escalations.IdentityRepository") as repo_cls:
            repo = repo_cls.return_value
            repo.get_user_by_email = AsyncMock(return_value=user)
            repo.get_active_roles = AsyncMock(return_value=["teacher"])
            resp = client.get(
                "/v1/teacher/lookup?email=teacher%40gilaniai.com",
                headers={"Authorization": "Bearer tok"},
            )
        assert resp.status_code == 404
        assert "active, verified teacher" in resp.json()["error"]["message"]

    def test_lookup_accepts_active_verified_teacher(self):
        from types import SimpleNamespace

        client = _make_client(teacher_profile_status="verified")
        user = SimpleNamespace(
            id=USER_ID,
            email="teacher@gilaniai.com",
            status="active",
            email_verified_at=_NOW,
        )
        profile = SimpleNamespace(display_name="Teacher One")
        with patch("api.api.v1.teacher_escalations.IdentityRepository") as repo_cls:
            repo = repo_cls.return_value
            repo.get_user_by_email = AsyncMock(return_value=user)
            repo.get_active_roles = AsyncMock(return_value=["teacher"])
            repo.get_profile = AsyncMock(return_value=profile)
            resp = client.get(
                "/v1/teacher/lookup?email=teacher%40gilaniai.com",
                headers={"Authorization": "Bearer tok"},
            )
        assert resp.status_code == 200
        assert resp.json()["display_name"] == "Teacher One"


# ---------------------------------------------------------------------------
# SSE Chat stream endpoint
# ---------------------------------------------------------------------------


class TestChatStream:
    def test_send_message_streams_sse(self):
        """POST /v1/chat/{id}/message returns SSE content-type with text-delta frames."""
        from api.ai.base import StreamChunk

        async def _mock_stream(*args, **kwargs):
            yield StreamChunk(text="Hello ")
            yield StreamChunk(text="world!")
            yield StreamChunk(text="", is_final=True, finish_reason="stop")

        client = _make_client()
        with (
            patch("api.api.v1.chat.get_task_llm_provider", new_callable=AsyncMock) as mock_factory,
            patch("api.api.v1.chat.LearningRepository") as mock_repo_cls,
        ):
            mock_provider = MagicMock()
            mock_provider.stream = _mock_stream
            mock_provider.provider_name = "gemini"
            mock_provider.resolved_model = "gemini-2.5-flash"
            mock_factory.return_value = mock_provider

            mock_repo = MagicMock()
            mock_repo.get_thread = AsyncMock(return_value=MagicMock(curriculum=None))
            mock_repo.get_last_message = AsyncMock(return_value=None)
            mock_repo.list_recent_messages = AsyncMock(return_value=[])
            mock_repo.insert_message = AsyncMock(return_value=MagicMock(id=MSG_ID))
            mock_repo.update_message_state = AsyncMock(return_value=MagicMock(id=MSG_ID))
            mock_repo.delete_message = AsyncMock()
            mock_repo_cls.return_value = mock_repo

            resp = client.post(
                f"/v1/chat/{THREAD_ID}/message",
                headers={"Authorization": "Bearer tok"},
                json={
                    "messages": [{"role": "user", "content": "What is photosynthesis?"}],
                },
            )

        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]
        body = resp.text
        assert "text-delta" in body
        assert "[DONE]" in body

    def test_retry_rejects_content_that_does_not_match_persisted_user_turn(self):
        from types import SimpleNamespace

        client = _make_client()
        with (
            patch("api.api.v1.chat.get_task_llm_provider", new_callable=AsyncMock) as mock_factory,
            patch("api.api.v1.chat.LearningRepository") as mock_repo_cls,
        ):
            mock_repo = MagicMock()
            mock_repo.get_thread = AsyncMock(return_value=MagicMock(curriculum=None, subject=None))
            mock_repo.get_last_user_message = AsyncMock(
                return_value=SimpleNamespace(content="The persisted question")
            )
            mock_repo.get_last_message = AsyncMock(
                return_value=SimpleNamespace(role="assistant", id=MSG_ID)
            )
            mock_repo.delete_message = AsyncMock()
            mock_repo_cls.return_value = mock_repo

            response = client.post(
                f"/v1/chat/{THREAD_ID}/message",
                headers={"Authorization": "Bearer tok"},
                json={
                    "messages": [{"role": "user", "content": "A different question"}],
                    "is_retry": True,
                },
            )

        assert response.status_code == 200
        assert "Retry must match the most recent persisted user message." in response.text
        mock_repo.delete_message.assert_not_awaited()
        mock_factory.assert_not_called()

    def test_send_message_thread_not_found_returns_sse_error(self):
        client = _make_client()
        with patch("api.api.v1.chat.LearningRepository") as mock_repo_cls:
            mock_repo = MagicMock()
            mock_repo.get_thread = AsyncMock(return_value=None)
            mock_repo_cls.return_value = mock_repo

            resp = client.post(
                f"/v1/chat/{THREAD_ID}/message",
                headers={"Authorization": "Bearer tok"},
                json={"messages": [{"role": "user", "content": "hi"}]},
            )

        assert resp.status_code == 200
        body = resp.text
        assert '"type": "error"' in body
        assert "[DONE]" in body

    def test_send_message_requires_auth(self):
        from api.core.dependencies import get_db

        async def _stub_db():
            yield MagicMock(spec=AsyncSession)

        app.dependency_overrides = {get_db: _stub_db}
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.post(
            f"/v1/chat/{THREAD_ID}/message",
            json={"messages": [{"role": "user", "content": "hi"}]},
        )
        app.dependency_overrides = {}
        assert resp.status_code == 401

    def test_send_message_model_whitelist(self):
        """Non-whitelisted model must fallback to default, not error."""
        from api.ai.base import StreamChunk

        async def _mock_stream(*args, model="", **kwargs):
            # Confirm the model was normalized to default
            assert model == "gemini-2.5-flash"
            yield StreamChunk(text="ok", is_final=False)
            yield StreamChunk(text="", is_final=True, finish_reason="stop")

        client = _make_client()
        with (
            patch("api.api.v1.chat.get_task_llm_provider", new_callable=AsyncMock) as mock_factory,
            patch("api.api.v1.chat.LearningRepository") as mock_repo_cls,
        ):
            mock_provider = MagicMock()
            mock_provider.stream = _mock_stream
            mock_provider.provider_name = "gemini"
            mock_provider.resolved_model = "gemini-2.5-flash"
            mock_factory.return_value = mock_provider

            mock_repo = MagicMock()
            mock_repo.get_thread = AsyncMock(return_value=MagicMock(curriculum=None))
            mock_repo.get_last_message = AsyncMock(return_value=None)
            mock_repo.list_recent_messages = AsyncMock(return_value=[])
            mock_repo.insert_message = AsyncMock(return_value=MagicMock(id=MSG_ID))
            mock_repo.update_message_state = AsyncMock(return_value=MagicMock(id=MSG_ID))
            mock_repo_cls.return_value = mock_repo

            resp = client.post(
                f"/v1/chat/{THREAD_ID}/message",
                headers={"Authorization": "Bearer tok"},
                json={
                    "messages": [{"role": "user", "content": "hi"}],
                    "model": "malicious-model-override",
                },
            )
        assert resp.status_code == 200


def test_citation_audit_flags_unknown_ids_without_claiming_entailment():
    from api.api.v1.chat import _audit_citation_ids

    audit = _audit_citation_ids(
        "Newton's law is supported by [C1]. A nonexistent source [W9] is not valid. "
        "H2 is a formula.",
        [
            {"citation_id": "C1"},
            {"citation_id": "W1"},
        ],
    )

    assert audit["available_ids"] == ["C1", "W1"]
    assert audit["cited_ids"] == ["C1"]
    assert audit["unknown_ids"] == ["W9"]
    assert audit["uncited_ids"] == ["W1"]
    assert audit["has_unknown_ids"] is True


# ---------------------------------------------------------------------------
# Prompt builder
# ---------------------------------------------------------------------------


class TestPromptBuilder:
    def test_rag_injection_requires_exact_web_evidence_ids(self):
        from api.ai.prompt_builder import build_rag_injection

        injected = build_rag_injection(
            "Explain the current examination requirements.",
            "[W1] Official examination notice: https://example.test/notice",
        )
        assert "or [W1]" in injected
        assert "never invent titles, page numbers, URLs, or source IDs" in injected

    def test_build_chat_messages_injects_preamble(self):
        from api.ai.base import ChatMessage
        from api.ai.prompt_builder import build_chat_messages

        history = [ChatMessage(role="user", content="What is gravity?")]
        result = build_chat_messages(
            history,
            student_name="Alice",
            curriculum="A-Level",
            tutor_tone="friendly",
            tutor_style="socratic",
            tutor_depth="deep",
        )
        # First two messages are always the context preamble
        assert result[0].role == "user"
        assert "Alice" in result[0].content
        assert result[1].role == "assistant"
        # Last message is the actual query
        assert result[-1].content == "What is gravity?"

    def test_sanitize_user_input_strips_control_chars(self):
        from api.ai.prompt_builder import sanitize_user_input

        raw = "Hello\x00 world\x08!"
        assert "\x00" not in sanitize_user_input(raw)
        assert "\x08" not in sanitize_user_input(raw)

    def test_sanitize_curriculum_valid(self):
        from api.ai.prompt_builder import sanitize_curriculum

        assert sanitize_curriculum("a-level") == "A-Level"
        assert sanitize_curriculum("KCSE") == "KCSE"
        assert sanitize_curriculum("Custom Curriculum") == "Custom Curriculum"
        assert sanitize_curriculum("") is None
        assert sanitize_curriculum(None) is None

    def test_rag_injection_on_last_user_message(self):
        from api.ai.base import ChatMessage
        from api.ai.prompt_builder import build_chat_messages

        history = [
            ChatMessage(role="user", content="Explain osmosis."),
            ChatMessage(role="assistant", content="Osmosis is..."),
            ChatMessage(role="user", content="Give me an example."),
        ]
        result = build_chat_messages(
            history,
            student_name=None,
            curriculum=None,
            notes_context="Notes: water moves across membranes.",
        )
        # Only the LAST user message gets RAG injection
        last = result[-1]
        assert "student_notes" in last.content
        assert "Give me an example" in last.content
        # Earlier user messages are untouched
        earlier = [m for m in result if m.role == "user" and "Explain osmosis" in m.content]
        if earlier:
            assert "student_notes" not in earlier[0].content


class TestChatAttachmentValidation:
    def test_chat_attachment_rejects_mismatched_content_signature(self):
        client = _make_client()
        response = client.post(
            "/v1/chat/attachments/upload",
            headers={"Authorization": "Bearer tok"},
            files={"file": ("notes.pdf", b"not-a-pdf", "application/pdf")},
        )
        assert response.status_code == 422
        assert "contents do not match" in response.json()["error"]["message"]

    def test_chat_attachment_rejects_mismatched_filename_extension(self):
        client = _make_client()
        response = client.post(
            "/v1/chat/attachments/upload",
            headers={"Authorization": "Bearer tok"},
            files={"file": ("notes.txt", b"%PDF-1.7 valid PDF", "application/pdf")},
        )
        assert response.status_code == 422
        assert "extension does not match" in response.json()["error"]["message"]


def test_message_response_restores_citations_from_persisted_usage():
    from types import SimpleNamespace

    citation = {
        "citation_id": "C1",
        "source_type": "curriculum_resource",
        "source_id": str(uuid.uuid4()),
        "chunk_id": str(uuid.uuid4()),
        "chunk_index": 2,
        "title": "KCSE Physics Resource",
        "score": 0.91,
        "curriculum": "KCSE",
        "subject": "Physics",
        "level": "Form 3",
    }
    web_citation = {
        "citation_id": "W1",
        "source_type": "public_web_source",
        "title": "KNEC",
        "source_url": "https://www.knec.ac.ke",
    }
    stored_message = SimpleNamespace(
        id=MSG_ID,
        conversation_id=THREAD_ID,
        role="assistant",
        content="Force equals mass times acceleration [C1].",
        parts=[],
        status="complete",
        created_at=_NOW,
        usage={"citations": [citation, web_citation]},
    )

    response = MessageResponse.model_validate(stored_message)

    assert response.citations == [citation, web_citation]
