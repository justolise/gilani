"""
Unit tests for Teacher Lookup, Chat Attachment Upload, and Web Push Subscriptions.
"""

from __future__ import annotations

import base64
import io
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db
from api.db.models.identity import User, UserProfile, UserSettings
from api.db.repositories.learning_repository import LearningRepository
from api.main import app


def _make_student() -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email="student@gilaniai.site",
        roles=("student",),
        status="active",
    )


def _make_teacher() -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email="teacher@gilaniai.site",
        roles=("teacher",),
        status="active",
    )


@pytest.mark.asyncio
async def test_teacher_lookup_success():
    student = _make_student()
    teacher_id = uuid.uuid4()
    teacher_email = "mrs.kamau@gilaniai.site"

    mock_user = User(
        id=teacher_id,
        email=teacher_email,
        status="active",
        email_verified_at=datetime.now(UTC),
    )
    mock_profile = UserProfile(user_id=teacher_id, display_name="Mrs. Kamau")

    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(
        side_effect=[
            MagicMock(scalar_one_or_none=MagicMock(return_value=mock_user)),
            MagicMock(scalar_one_or_none=MagicMock(return_value=mock_profile)),
        ]
    )

    app.dependency_overrides[get_current_principal] = lambda: student
    app.dependency_overrides[get_db] = lambda: mock_db

    with patch(
        "api.api.v1.teacher_escalations.ensure_teacher_student_scope",
        new_callable=AsyncMock,
    ) as check_scope:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get(f"/v1/teacher/lookup?email={teacher_email}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == str(teacher_id)
        assert data["email"] == teacher_email
        assert data["display_name"] == "Mrs. Kamau"
        check_scope.assert_awaited_once_with(mock_db, teacher_id, student.user_id)


@pytest.mark.asyncio
async def test_teacher_lookup_handles_missing_display_name():
    student = _make_student()
    teacher_id = uuid.uuid4()
    teacher_email = "onungae5@gmail.com"
    mock_user = User(
        id=teacher_id,
        email=teacher_email,
        status="active",
        email_verified_at=datetime.now(UTC),
    )
    mock_profile = UserProfile(user_id=teacher_id, display_name=None)

    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(
        return_value=MagicMock(
            scalar_one_or_none=MagicMock(side_effect=[mock_user, "verified", mock_profile]),
            scalars=MagicMock(return_value=MagicMock(all=MagicMock(return_value=["teacher"]))),
        )
    )

    app.dependency_overrides[get_current_principal] = lambda: student
    app.dependency_overrides[get_db] = lambda: mock_db

    with patch(
        "api.api.v1.teacher_escalations.ensure_teacher_student_scope",
        new_callable=AsyncMock,
    ):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get(f"/v1/teacher/lookup?email={teacher_email}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == str(teacher_id)
        assert data["display_name"] == "onungae5"


@pytest.mark.asyncio
async def test_teacher_lookup_rejects_suspended_teacher():
    student = _make_student()
    teacher_id = uuid.uuid4()
    teacher_email = "suspended.teacher@gilaniai.site"
    mock_user = User(
        id=teacher_id,
        email=teacher_email,
        status="active",
        email_verified_at=datetime.now(UTC),
    )
    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(
        side_effect=[
            MagicMock(scalar_one_or_none=MagicMock(return_value=mock_user)),
            MagicMock(scalar_one_or_none=MagicMock(return_value=mock_user)),
            MagicMock(scalars=MagicMock(return_value=MagicMock(all=MagicMock(return_value=["teacher"])))),
            MagicMock(
                scalar_one_or_none=MagicMock(
                    return_value=SimpleNamespace(verification_status="suspended")
                )
            ),
        ]
    )

    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_current_principal] = lambda: student
    app.dependency_overrides[get_db] = lambda: mock_db

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get(f"/v1/teacher/lookup?email={teacher_email}")
        assert response.status_code == 404
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)


@pytest.mark.asyncio
async def test_teacher_lookup_not_found():
    student = _make_student()
    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(
        return_value=MagicMock(scalar_one_or_none=MagicMock(return_value=None))
    )

    app.dependency_overrides[get_current_principal] = lambda: student
    app.dependency_overrides[get_db] = lambda: mock_db

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get("/v1/teacher/lookup?email=unknown@gilaniai.site")
        assert resp.status_code == 404


@pytest.mark.asyncio
async def test_teacher_lookup_rejects_student_account():
    student = _make_student()
    target_student_id = uuid.uuid4()
    mock_user = User(id=target_student_id, email="other_student@gilaniai.site", status="active")

    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(
        return_value=MagicMock(
            scalar_one_or_none=MagicMock(return_value=mock_user),
            scalars=MagicMock(return_value=MagicMock(all=MagicMock(return_value=["student"]))),
        )
    )

    app.dependency_overrides[get_current_principal] = lambda: student
    app.dependency_overrides[get_db] = lambda: mock_db

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get("/v1/teacher/lookup?email=other_student@gilaniai.site")
        assert resp.status_code == 404


@pytest.mark.asyncio
async def test_teacher_can_read_messages_through_an_authorized_escalation():
    teacher = _make_teacher()
    escalation_id = uuid.uuid4()
    conversation_id = uuid.uuid4()
    student_id = uuid.uuid4()
    escalation = SimpleNamespace(
        id=escalation_id,
        conversation_id=conversation_id,
        user_id=student_id,
        reviewer_id=teacher.user_id,
    )
    message = SimpleNamespace(
        id=uuid.uuid4(),
        conversation_id=conversation_id,
        role="assistant",
        content="Here is the explanation.",
        parts=[],
        status="complete",
        created_at=datetime.now(UTC),
    )
    previous_overrides = app.dependency_overrides.copy()
    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_current_principal] = lambda: teacher
    app.dependency_overrides[get_db] = lambda: AsyncMock()

    with (
        patch.object(
            LearningRepository,
            "get_escalation_by_id",
            new_callable=AsyncMock,
            return_value=escalation,
        ),
        patch.object(
            LearningRepository,
            "get_thread",
            new_callable=AsyncMock,
            return_value=SimpleNamespace(id=conversation_id, user_id=student_id),
        ),
        patch.object(
            LearningRepository,
            "list_messages",
            new_callable=AsyncMock,
            return_value=[message],
        ),
        patch.object(
            LearningRepository,
            "count_messages",
            new_callable=AsyncMock,
            return_value=1,
        ),
        patch(
            "api.api.v1.teacher_escalations.ensure_teacher_student_scope",
            new_callable=AsyncMock,
        ),
    ):
        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.get(f"/v1/teacher/escalations/{escalation_id}/messages")
            assert response.status_code == 200
            assert response.json()["total"] == 1
            assert response.json()["messages"][0]["content"] == "Here is the explanation."
        finally:
            app.dependency_overrides.clear()
            app.dependency_overrides.update(previous_overrides)


@pytest.mark.asyncio
async def test_teacher_cannot_read_an_escalation_assigned_to_another_teacher():
    teacher = _make_teacher()
    escalation_id = uuid.uuid4()
    escalation = SimpleNamespace(
        id=escalation_id,
        conversation_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        reviewer_id=uuid.uuid4(),
    )
    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_current_principal] = lambda: teacher
    app.dependency_overrides[get_db] = lambda: AsyncMock()

    with (
        patch.object(
            LearningRepository,
            "get_escalation_by_id",
            new_callable=AsyncMock,
            return_value=escalation,
        ),
        patch.object(LearningRepository, "get_thread", new_callable=AsyncMock) as get_thread,
    ):
        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.get(f"/v1/teacher/escalations/{escalation_id}/messages")
            assert response.status_code == 404
            get_thread.assert_not_awaited()
        finally:
            app.dependency_overrides.clear()
            app.dependency_overrides.update(previous_overrides)


@pytest.mark.asyncio
async def test_chat_attachment_upload():
    student = _make_student()

    app.dependency_overrides[get_current_principal] = lambda: student

    mock_storage = AsyncMock()
    mock_storage.put_object = AsyncMock()
    mock_storage.get_signed_url = AsyncMock(
        return_value="https://storage.gilaniai.site/signed/attachment.png"
    )

    with patch("api.storage.factory.get_storage_adapter", return_value=mock_storage):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            file_data = b"\x89PNG\r\n\x1a\nFake PNG bytes for test"
            resp = await client.post(
                "/v1/chat/attachments/upload",
                files={"file": ("test.png", io.BytesIO(file_data), "image/png")},
            )
            assert resp.status_code == 201
            data = resp.json()
            assert data["filename"] == "test.png"
            assert data["content_type"] == "image/png"
            assert data["size_bytes"] == len(file_data)
            assert data["url"] == "https://storage.gilaniai.site/signed/attachment.png"
            assert "chat-attachments/" in data["storage_key"]


@pytest.mark.asyncio
async def test_push_subscribe_and_unsubscribe():
    student = _make_student()
    mock_settings = UserSettings(
        user_id=student.user_id,
        custom_preferences={},
    )

    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(
        return_value=MagicMock(scalar_one_or_none=MagicMock(return_value=mock_settings))
    )
    mock_db.commit = AsyncMock()

    app.dependency_overrides[get_current_principal] = lambda: student
    app.dependency_overrides[get_db] = lambda: mock_db

    sub_payload = {
        "endpoint": "https://fcm.googleapis.com/fcm/send/fake-endpoint",
        "keys": {
            "p256dh": base64.urlsafe_b64encode(b"\x04" + b"p" * 64).decode().rstrip("="),
            "auth": base64.urlsafe_b64encode(b"a" * 16).decode().rstrip("="),
        },
    }

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Subscribe
        sub_resp = await client.post(
            "/v1/notifications/push/subscribe",
            json={"subscription": sub_payload},
        )
        assert sub_resp.status_code == 200
        assert sub_resp.json()["ok"] is True
        assert mock_settings.custom_preferences.get("push_subscription") == sub_payload

        # Unsubscribe
        unsub_resp = await client.delete("/v1/notifications/push/unsubscribe")
        assert unsub_resp.status_code == 200
        assert unsub_resp.json()["ok"] is True
        assert "push_subscription" not in mock_settings.custom_preferences


@pytest.mark.asyncio
async def test_push_public_key_is_public_and_never_exposes_private_key():
    with (
        patch("api.api.v1.notifications.settings.vapid_public_key", "public-vapid-key"),
        patch("api.api.v1.notifications.settings.vapid_private_key", "private-vapid-key"),
    ):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            response = await client.get("/v1/notifications/push/public-key")

    assert response.status_code == 200
    assert response.json() == {"public_key": "public-vapid-key"}


@pytest.mark.asyncio
async def test_push_public_key_reports_missing_runtime_vapid_configuration():
    with (
        patch("api.api.v1.notifications.settings.vapid_public_key", ""),
        patch("api.api.v1.notifications.settings.vapid_private_key", ""),
    ):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            response = await client.get("/v1/notifications/push/public-key")

    assert response.status_code == 503
    assert "VAPID_PUBLIC_KEY" in response.json()["error"]["message"]
