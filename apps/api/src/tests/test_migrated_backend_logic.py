"""
Unit tests for the new migrated backend features:
1. In-app notifications router (/v1/notifications)
2. Message edit and deletion (/v1/threads/{id}/messages/{id})
3. Note deletion and retry (/v1/notes/{id})
4. Teacher escalation resolution message injection
"""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db
from api.db.models.communications import Notification
from api.db.models.identity import UserProfile
from api.db.models.learning import Conversation, Escalation, Message
from api.main import app


def _make_principal(roles: list[str]) -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email="test@gilaniai.site",
        roles=tuple(roles),
        status="active",
    )


@pytest.fixture
def student_principal() -> AuthenticatedPrincipal:
    return _make_principal(["student"])


@pytest.fixture
def teacher_principal() -> AuthenticatedPrincipal:
    return _make_principal(["teacher"])


@pytest.mark.asyncio
async def test_list_notifications(student_principal: AuthenticatedPrincipal):
    notif = Notification(
        id=uuid.uuid4(),
        user_id=student_principal.user_id,
        title="Welcome",
        body="Welcome to GilaniAI!",
        type="info",
        read=False,
        link="/tutor",
    )
    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(
        return_value=MagicMock(
            scalars=MagicMock(return_value=MagicMock(all=MagicMock(return_value=[notif])))
        )
    )
    mock_db.scalar = AsyncMock(return_value=1)

    app.dependency_overrides[get_current_principal] = lambda: student_principal
    app.dependency_overrides[get_db] = lambda: mock_db

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get("/v1/notifications")
        assert resp.status_code == 200
        data = resp.json()
        assert data["unread_count"] == 1
        assert len(data["items"]) == 1
        assert data["items"][0]["title"] == "Welcome"
        assert data["items"][0]["message"] == "Welcome to GilaniAI!"


@pytest.mark.asyncio
async def test_mark_notifications_read(student_principal: AuthenticatedPrincipal):
    mock_db = AsyncMock()
    mock_res = MagicMock(rowcount=3)
    mock_db.execute = AsyncMock(return_value=mock_res)
    mock_db.commit = AsyncMock()

    app.dependency_overrides[get_current_principal] = lambda: student_principal
    app.dependency_overrides[get_db] = lambda: mock_db

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.patch("/v1/notifications/mark-read", json={})
        assert resp.status_code == 200
        assert resp.json()["marked_count"] == 3


@pytest.mark.asyncio
async def test_delete_notification(student_principal: AuthenticatedPrincipal):
    notif_id = uuid.uuid4()
    mock_db = AsyncMock()
    mock_res = MagicMock(rowcount=1)
    mock_db.execute = AsyncMock(return_value=mock_res)
    mock_db.commit = AsyncMock()

    app.dependency_overrides[get_current_principal] = lambda: student_principal
    app.dependency_overrides[get_db] = lambda: mock_db

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.delete(f"/v1/notifications/{notif_id}")
        assert resp.status_code == 204


@pytest.mark.asyncio
async def test_edit_user_message(student_principal: AuthenticatedPrincipal):
    thread_id = uuid.uuid4()
    msg_id = uuid.uuid4()

    mock_thread = Conversation(id=thread_id, user_id=student_principal.user_id)
    mock_msg = Message(
        id=msg_id,
        conversation_id=thread_id,
        user_id=student_principal.user_id,
        role="user",
        content="Original question",
    )

    mock_db = AsyncMock()
    # 1st call get_thread, 2nd call get_message in service, 3rd call get_message in repo
    mock_db.execute = AsyncMock(
        return_value=MagicMock(
            scalar_one_or_none=MagicMock(side_effect=[mock_thread, mock_msg, mock_msg])
        )
    )
    mock_db.commit = AsyncMock()
    mock_db.flush = AsyncMock()

    app.dependency_overrides[get_current_principal] = lambda: student_principal
    app.dependency_overrides[get_db] = lambda: mock_db

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.patch(
            f"/v1/threads/{thread_id}/messages/{msg_id}",
            json={"content": "Updated question"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["edited_message"]["content"] == "Updated question"


@pytest.mark.asyncio
async def test_delete_message(student_principal: AuthenticatedPrincipal):
    thread_id = uuid.uuid4()
    msg_id = uuid.uuid4()

    mock_thread = Conversation(id=thread_id, user_id=student_principal.user_id)
    mock_msg = Message(
        id=msg_id,
        conversation_id=thread_id,
        user_id=student_principal.user_id,
        role="assistant",
        content="Answer",
    )

    mock_db = AsyncMock()
    # 1. get_thread, 2. get_message, 3. get_message inside repo.delete_message
    mock_db.execute = AsyncMock(
        return_value=MagicMock(
            scalar_one_or_none=MagicMock(side_effect=[mock_thread, mock_msg, mock_msg])
        )
    )
    mock_db.delete = AsyncMock()
    mock_db.commit = AsyncMock()

    app.dependency_overrides[get_current_principal] = lambda: student_principal
    app.dependency_overrides[get_db] = lambda: mock_db

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.delete(f"/v1/threads/{thread_id}/messages/{msg_id}")
        assert resp.status_code == 204


@pytest.mark.asyncio
async def test_delete_note(student_principal: AuthenticatedPrincipal):
    note_id = uuid.uuid4()
    mock_db = AsyncMock()
    # execute delete_note_chunks then execute delete note (rowcount=1)
    mock_res = MagicMock(rowcount=1)
    mock_db.execute = AsyncMock(side_effect=[MagicMock(), mock_res])
    mock_db.commit = AsyncMock()

    app.dependency_overrides[get_current_principal] = lambda: student_principal
    app.dependency_overrides[get_db] = lambda: mock_db

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.delete(f"/v1/notes/{note_id}")
        assert resp.status_code == 204


@pytest.mark.asyncio
async def test_teacher_review_escalation_injects_message(
    teacher_principal: AuthenticatedPrincipal, monkeypatch
):
    esc_id = uuid.uuid4()
    student_id = uuid.uuid4()
    convo_id = uuid.uuid4()

    mock_esc = Escalation(
        id=esc_id,
        user_id=student_id,
        conversation_id=convo_id,
        reviewer_id=teacher_principal.user_id,
        status="in_review",
        reason="Help needed",
    )
    mock_teacher_profile = UserProfile(
        user_id=teacher_principal.user_id,
        display_name="Teacher Mary",
    )
    mock_student_profile = UserProfile(
        user_id=student_id,
        display_name="Student Jane",
    )

    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    mock_db.commit = AsyncMock()

    learning_repo = MagicMock()
    learning_repo.get_escalation_by_id = AsyncMock(return_value=mock_esc)
    learning_repo.claim_escalation_for_review = AsyncMock(return_value=mock_esc)

    identity_repo = MagicMock()
    identity_repo.get_profile = AsyncMock(side_effect=[mock_teacher_profile, mock_student_profile])
    identity_repo.get_user_by_id = AsyncMock(return_value=None)

    monkeypatch.setattr(
        "api.api.v1.teacher_escalations.LearningRepository",
        lambda _db: learning_repo,
    )
    monkeypatch.setattr(
        "api.api.v1.teacher_escalations.IdentityRepository",
        lambda _db: identity_repo,
    )
    monkeypatch.setattr(
        "api.api.v1.teacher_escalations.ensure_teacher_student_scope",
        AsyncMock(),
    )
    app.dependency_overrides[get_current_principal] = lambda: teacher_principal
    app.dependency_overrides[get_db] = lambda: mock_db

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.patch(
            f"/v1/teacher/escalations/{esc_id}/review",
            json={
                "status": "resolved",
                "resolution_note": "Here is how to solve the quadratic equation.",
            },
        )
        assert resp.status_code == 200
        assert mock_db.add.call_count >= 2  # Message + Notification + AuditLog
