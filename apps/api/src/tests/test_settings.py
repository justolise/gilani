"""
Unit tests for the role-aware Settings API (/v1/settings).
Tests student, teacher, and admin permissions, clear-chat, export,
and OTP-based account deletion flows.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db, get_redis
from api.db.models.identity import User, UserProfile, UserSettings
from api.main import app
from api.services.settings_service import _IN_MEMORY_DELETION_OTPS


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


@pytest.fixture
def admin_principal() -> AuthenticatedPrincipal:
    return _make_principal(["admin"])


@pytest.mark.asyncio
async def test_student_gets_settings(student_principal: AuthenticatedPrincipal):
    mock_user = User(id=student_principal.user_id, email=student_principal.email, status="active")
    mock_profile = UserProfile(
        user_id=student_principal.user_id,
        display_name="Student One",
        curriculum="KCSE",
        grade_level="Form 4",
        onboarding_completed=True,
    )
    mock_settings = UserSettings(
        user_id=student_principal.user_id,
        language="sw",
        tutor_tone="socratic",
        cookie_consent=True,
        cookie_categories=["necessary", "functional"],
        avatar_url="https://img.gilaniai.site/avatar1.png",
    )

    mock_db = AsyncMock()
    # 1st call: user, 2nd: profile, 3rd: settings
    mock_db.execute = AsyncMock(
        return_value=MagicMock(
            scalar_one_or_none=MagicMock(side_effect=[mock_user, mock_profile, mock_settings])
        )
    )

    app.dependency_overrides[get_current_principal] = lambda: student_principal
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_redis] = lambda: None

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get("/v1/settings")
        assert resp.status_code == 200
        data = resp.json()
        assert data["display_name"] == "Student One"
        assert data["curriculum"] == "KCSE"
        assert data["locale"]["language"] == "sw"
        assert data["pedagogy"]["tutor_tone"] == "socratic"
        assert data["consent"]["cookie_consent"] is True
        assert "functional" in data["consent"]["cookie_categories"]
        assert data["avatar_url"] == "https://img.gilaniai.site/avatar1.png"
        # Role-gated settings must be None for student
        assert data["teacher_settings"] is None
        assert data["admin_settings"] is None


@pytest.mark.asyncio
async def test_teacher_gets_teacher_settings(teacher_principal: AuthenticatedPrincipal):
    mock_user = User(id=teacher_principal.user_id, email=teacher_principal.email, status="active")
    mock_profile = UserProfile(
        user_id=teacher_principal.user_id,
        display_name="Tr. Kamau",
        onboarding_completed=True,
    )
    mock_settings = UserSettings(
        user_id=teacher_principal.user_id,
        teacher_settings={
            "assigned_curricula": ["KCSE", "CBC"],
            "specializations": ["Mathematics", "Physics"],
            "notification_email_on_escalation": True,
            "auto_claim_subject_escalations": False,
        },
    )

    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(
        return_value=MagicMock(
            scalar_one_or_none=MagicMock(side_effect=[mock_user, mock_profile, mock_settings])
        )
    )

    app.dependency_overrides[get_current_principal] = lambda: teacher_principal
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_redis] = lambda: None

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get("/v1/settings")
        assert resp.status_code == 200
        data = resp.json()
        assert data["teacher_settings"] is not None
        assert data["teacher_settings"]["assigned_curricula"] == ["KCSE", "CBC"]
        assert data["admin_settings"] is None


@pytest.mark.asyncio
async def test_student_cannot_update_admin_or_teacher_settings(
    student_principal: AuthenticatedPrincipal,
):
    mock_db = AsyncMock()
    app.dependency_overrides[get_current_principal] = lambda: student_principal
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_redis] = lambda: None

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Attempting to update admin settings as student must return 403 Forbidden
        resp = await client.patch(
            "/v1/settings",
            json={"admin_settings": {"maintenance_mode": True}},
        )
        assert resp.status_code == 403
        assert "Admin settings require the 'admin' role" in resp.text


@pytest.mark.asyncio
async def test_update_settings_persists_locale_and_cookies(
    student_principal: AuthenticatedPrincipal,
):
    mock_user = User(id=student_principal.user_id, email=student_principal.email, status="active")
    mock_profile = UserProfile(
        user_id=student_principal.user_id,
        display_name="Student",
        onboarding_completed=True,
    )
    mock_settings = UserSettings(user_id=student_principal.user_id)

    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    # update_settings flow:
    # 1. get_profile (mock_profile)
    # 2. get_or_create_settings (mock_settings)
    # 3. get_settings -> get_user_by_id (mock_user)
    # 4. get_settings -> get_profile (mock_profile)
    # 5. get_settings -> get_or_create_settings (mock_settings)
    mock_db.execute = AsyncMock(
        return_value=MagicMock(
            scalar_one_or_none=MagicMock(
                side_effect=[mock_profile, mock_settings, mock_user, mock_profile, mock_settings]
            )
        )
    )
    mock_db.commit = AsyncMock()

    app.dependency_overrides[get_current_principal] = lambda: student_principal
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_redis] = lambda: None

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.patch(
            "/v1/settings",
            json={
                "avatar_url": "https://img.gilaniai.site/new-avatar.png",
                "locale": {
                    "language": "sw",
                    "date_format": "DD/MM/YYYY",
                    "time_zone": "Africa/Nairobi",
                },
                "consent": {
                    "disclaimer_accepted": True,
                    "cookie_consent": True,
                    "cookie_categories": ["necessary", "functional", "analytics"],
                    "analytics_consent": True,
                },
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["locale"]["language"] == "sw"
        assert data["consent"]["cookie_consent"] is True
        assert "analytics" in data["consent"]["cookie_categories"]


@pytest.mark.asyncio
async def test_clear_chat_history(student_principal: AuthenticatedPrincipal):
    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    mock_msg_res = MagicMock(rowcount=5)
    mock_th_res = MagicMock(rowcount=2)
    mock_db.execute = AsyncMock(side_effect=[mock_msg_res, mock_th_res])
    mock_db.commit = AsyncMock()

    app.dependency_overrides[get_current_principal] = lambda: student_principal
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_redis] = lambda: None

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post("/v1/settings/clear-chat")
        assert resp.status_code == 200
        data = resp.json()
        assert data["cleared"] is True
        assert data["messages_deleted"] == 5
        assert data["threads_deleted"] == 2


@pytest.mark.asyncio
async def test_export_data(student_principal: AuthenticatedPrincipal):
    mock_user = User(id=student_principal.user_id, email=student_principal.email, status="active")
    mock_profile = UserProfile(
        user_id=student_principal.user_id,
        display_name="Student",
        onboarding_completed=True,
    )
    mock_settings = UserSettings(user_id=student_principal.user_id)

    mock_db = AsyncMock()
    empty_rows = MagicMock()
    empty_rows.scalars.return_value.all.return_value = []
    mock_db.execute = AsyncMock(
        side_effect=[
            MagicMock(scalar_one_or_none=MagicMock(return_value=mock_user)),
            MagicMock(scalar_one_or_none=MagicMock(return_value=mock_profile)),
            MagicMock(scalar_one_or_none=MagicMock(return_value=mock_settings)),
            *[empty_rows for _ in range(15)],
        ]
    )

    app.dependency_overrides[get_current_principal] = lambda: student_principal
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_redis] = lambda: None

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get("/v1/settings/export")
        assert resp.status_code == 200
        data = resp.json()
        assert data["threads_count"] == 0
        assert data["notes_count"] == 0
        assert data["quizzes_count"] == 0
        assert data["plans_count"] == 0
        assert data["data"]["conversations"] == []
        assert "messages" in data["data"]
        assert "payments" in data["data"]


@pytest.mark.asyncio
async def test_request_and_confirm_account_deletion_otp(student_principal: AuthenticatedPrincipal):
    mock_user = User(id=student_principal.user_id, email="student@gilaniai.site", status="active")
    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    mock_db.execute = AsyncMock(
        return_value=MagicMock(scalar_one_or_none=MagicMock(return_value=mock_user))
    )
    mock_db.delete = AsyncMock()
    mock_db.commit = AsyncMock()

    app.dependency_overrides[get_current_principal] = lambda: student_principal
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_redis] = lambda: None

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # 1. Request deletion OTP
        req_resp = await client.post("/v1/settings/request-deletion")
        assert req_resp.status_code == 200
        assert req_resp.json()["status"] == "otp_sent"

        # Check in-memory OTP was stored
        assert student_principal.user_id in _IN_MEMORY_DELETION_OTPS
        _otp_hash, _, _attempts = _IN_MEMORY_DELETION_OTPS[student_principal.user_id]

        # 2. Reject incorrect OTP
        bad_resp = await client.post(
            "/v1/settings/confirm-deletion",
            json={"otp": "000000"},
        )
        assert bad_resp.status_code == 400
        assert "Invalid verification code" in bad_resp.text

        # Repeated guesses are bounded; the challenge is invalidated after five failures.
        locked_resp = bad_resp
        for _ in range(4):
            locked_resp = await client.post(
                "/v1/settings/confirm-deletion",
                json={"otp": "000000"},
            )
        assert locked_resp.status_code == 400
        assert "Too many incorrect codes" in locked_resp.text
        assert student_principal.user_id not in _IN_MEMORY_DELETION_OTPS

        # 3. Confirm with a fresh valid OTP (set directly in memory)
        valid_otp = "852963"
        _IN_MEMORY_DELETION_OTPS[student_principal.user_id] = (
            hashlib.sha256(valid_otp.encode()).hexdigest(),
            datetime.now(UTC).timestamp() + 600,
            0,
        )

        confirm_resp = await client.post(
            "/v1/settings/confirm-deletion",
            json={"otp": valid_otp},
        )
        assert confirm_resp.status_code == 200
        data = confirm_resp.json()
        assert data["deleted"] is True
        assert str(student_principal.user_id) == data["user_id"]
        assert mock_user.status == "deleted"
        assert mock_user.email is None
        assert mock_user.tokens_valid_after is not None
        assert mock_db.commit.await_count >= 1


@pytest.mark.asyncio
async def test_admin_cannot_delete_account(admin_principal: AuthenticatedPrincipal):
    mock_db = AsyncMock()
    app.dependency_overrides[get_current_principal] = lambda: admin_principal
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_redis] = lambda: None

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post("/v1/settings/request-deletion")
        assert resp.status_code == 403
        assert "Admin accounts cannot be self-deleted" in resp.text
