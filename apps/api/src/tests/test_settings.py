"""
Unit tests for the role-aware Settings API (/v1/settings).
Tests student, teacher, and admin permissions, clear-chat, export,
and OTP-based account deletion flows.
"""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db, get_redis
from api.db.models.commerce import OutboxEvent
from api.db.models.identity import User, UserIdentity, UserProfile, UserSettings
from api.main import app
from api.services.settings_service import _sanitize_export_value


class _FakeRedis:
    def __init__(self) -> None:
        self.values: dict[str, str | int] = {}

    async def set(self, key: str, value: str, ex: int | None = None, nx: bool = False):
        if nx and key in self.values:
            return None
        self.values[key] = value
        return True

    async def get(self, key: str):
        value = self.values.get(key)
        return str(value) if value is not None else None

    async def delete(self, *keys: str):
        for key in keys:
            self.values.pop(key, None)
        return len(keys)

    async def eval(self, script: str, numkeys: int, key: str, field: str, expected: str):
        import json

        raw = self.values.get(key)
        if raw is None:
            return 0
        payload = json.loads(str(raw))
        if payload.get(field) != expected:
            return 0
        self.values.pop(key, None)
        return 1

    async def incr(self, key: str):
        value = int(self.values.get(key, 0)) + 1
        self.values[key] = value
        return value

    async def expire(self, key: str, ttl: int):
        return key in self.values

    async def scan_iter(self, match: str):
        prefix = match.removesuffix("*")
        for key in list(self.values):
            if key.startswith(prefix):
                yield key


def _make_principal(roles: list[str]) -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email="test@gilaniai.site",
        roles=tuple(roles),
        status="active",
    )


def test_export_sanitizer_removes_nested_credentials_but_keeps_usage_counts():
    payload = {
        "input_tokens": 120,
        "access_token": "do-not-export",
        "token_hash": "do-not-export",
        "metadata": {
            "api_key": "do-not-export",
            "score": 0.95,
            "session_token": "do-not-export",
        },
        "password_hash": "do-not-export",
    }

    assert _sanitize_export_value(payload) == {
        "input_tokens": 120,
        "metadata": {"score": 0.95},
    }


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
    mock_db.add = MagicMock()
    mock_db.commit = AsyncMock()
    mock_db.execute = AsyncMock(
        return_value=MagicMock(
            scalar_one_or_none=MagicMock(side_effect=[mock_user, mock_profile, mock_settings])
        )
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
        assert "messages" in data["records"]
        assert "payments" in data["records"]
        assert "audit_events" in data["records"]
        audit_event = mock_db.add.call_args.args[0]
        assert audit_event.action == "account.data_exported"
        assert audit_event.metadata_ == {"format": "json"}
        mock_db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_deletion_otp_is_cleared_when_email_delivery_fails(
    student_principal: AuthenticatedPrincipal,
):
    mock_user = User(id=student_principal.user_id, email="student@gilaniai.site", status="active")
    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(
        return_value=MagicMock(scalar_one_or_none=MagicMock(return_value=mock_user))
    )
    redis = _FakeRedis()

    app.dependency_overrides[get_current_principal] = lambda: student_principal
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_redis] = lambda: redis

    with patch("api.services.settings_service.EmailService") as email_cls:
        email_cls.return_value.send_email = AsyncMock(return_value=False)
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/v1/settings/request-deletion")

    assert response.status_code == 503
    assert f"deletion_otp:{student_principal.user_id}" not in redis.values
    assert f"deletion_otp_cooldown:{student_principal.user_id}" not in redis.values
    email_cls.return_value.send_email.assert_awaited_once()


@pytest.mark.asyncio
async def test_request_and_confirm_account_deletion_otp(student_principal: AuthenticatedPrincipal):
    mock_user = User(id=student_principal.user_id, email="student@gilaniai.site", status="active")
    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    linked_identity = UserIdentity(
        id=uuid.uuid4(),
        user_id=student_principal.user_id,
        issuer="https://project.supabase.co/auth/v1",
        subject=str(uuid.uuid4()),
    )
    user_result = MagicMock(scalar_one_or_none=MagicMock(return_value=mock_user))
    empty_result = MagicMock(
        scalars=MagicMock(return_value=MagicMock(all=MagicMock(return_value=[])))
    )
    identity_result = MagicMock(
        scalars=MagicMock(return_value=MagicMock(all=MagicMock(return_value=[linked_identity])))
    )
    mock_db.execute = AsyncMock(
        side_effect=[
            user_result,
            user_result,
            empty_result,
            empty_result,
            identity_result,
            *([empty_result] * 40),
        ]
    )
    mock_db.commit = AsyncMock()
    redis = _FakeRedis()

    app.dependency_overrides[get_current_principal] = lambda: student_principal
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_redis] = lambda: redis

    with (
        patch("api.services.settings_service.secrets.randbelow", return_value=752963),
        patch("api.services.settings_service.EmailService") as email_cls,
        patch(
            "api.services.settings_service.SupabaseAuthClient.delete_user",
            new_callable=AsyncMock,
        ) as delete_auth_user,
    ):
        email_cls.return_value.send_email = AsyncMock(return_value=True)
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            req_resp = await client.post("/v1/settings/request-deletion")
            assert req_resp.status_code == 200
            assert req_resp.json()["status"] == "otp_sent"

            bad_resp = await client.post(
                "/v1/settings/confirm-deletion",
                json={"otp": "000000"},
            )
            assert bad_resp.status_code == 400
            assert "Invalid or expired" in bad_resp.text

            confirm_resp = await client.post(
                "/v1/settings/confirm-deletion",
                json={"otp": "852963"},
            )
            assert confirm_resp.status_code == 200
            data = confirm_resp.json()
            assert data["deleted"] is False
            assert str(student_principal.user_id) == data["user_id"]
            assert mock_user.status == "deletion_pending"
            assert mock_user.email == "student@gilaniai.site"
            assert mock_user.email_verified_at is None
            assert mock_user.tokens_valid_after is not None
            assert "being finalized" in data["message"]
            delete_auth_user.assert_not_awaited()
            queued_event = next(
                call.args[0]
                for call in mock_db.add.call_args_list
                if isinstance(call.args[0], OutboxEvent)
            )
            assert queued_event.event_type == "account.deletion.execute"
            assert queued_event.payload["user_id"] == str(student_principal.user_id)

    assert f"deletion_otp:{student_principal.user_id}" not in redis.values
    assert f"deletion_otp_cooldown:{student_principal.user_id}" not in redis.values


@pytest.mark.asyncio
async def test_account_deletion_fails_closed_without_redis(
    student_principal: AuthenticatedPrincipal,
):
    app.dependency_overrides[get_current_principal] = lambda: student_principal
    app.dependency_overrides[get_db] = lambda: AsyncMock()
    app.dependency_overrides[get_redis] = lambda: None

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post("/v1/settings/request-deletion")
        assert resp.status_code == 503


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


@pytest.mark.asyncio
async def test_mobile_archive_export_link_is_short_lived_and_single_use(
    student_principal: AuthenticatedPrincipal,
):
    from urllib.parse import parse_qs, urlparse

    mock_user = User(
        id=student_principal.user_id,
        email="student@gilaniai.site",
        status="active",
    )
    mock_db = AsyncMock()
    redis = _FakeRedis()
    app.dependency_overrides[get_current_principal] = lambda: student_principal
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_redis] = lambda: redis

    with (
        patch(
            "api.api.v1.settings.IdentityRepository.get_user_by_id",
            new_callable=AsyncMock,
            return_value=mock_user,
        ),
        patch(
            "api.api.v1.settings.IdentityRepository.get_active_roles",
            new_callable=AsyncMock,
            return_value=["student"],
        ),
        patch(
            "api.api.v1.settings.SettingsService.export_data",
            new_callable=AsyncMock,
            return_value=MagicMock(),
        ),
        patch(
            "api.api.v1.settings.build_account_export_archive",
            new_callable=AsyncMock,
            return_value=b"PK\x03\x04test-zip",
        ),
        patch("api.api.v1.settings._record_export_audit", new_callable=AsyncMock),
    ):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            link_response = await client.post("/v1/settings/export/archive-link")
            assert link_response.status_code == 200
            link_data = link_response.json()
            assert link_data["expires_in_seconds"] == 60
            token = parse_qs(urlparse(link_data["download_path"]).query)["token"][0]
            assert len(token) >= 32

            throttled_link_response = await client.post("/v1/settings/export/archive-link")
            assert throttled_link_response.status_code == 429

            download_response = await client.get(
                "/v1/settings/export/archive-download",
                params={"token": token},
            )
            assert download_response.status_code == 200
            assert download_response.content == b"PK\x03\x04test-zip"
            assert download_response.headers["content-type"] == "application/zip"
            assert download_response.headers["cache-control"] == "no-store, private"
            assert "attachment;" in download_response.headers["content-disposition"]

            replay_response = await client.get(
                "/v1/settings/export/archive-download",
                params={"token": token},
            )
            assert replay_response.status_code == 400
            assert "invalid or expired" in replay_response.text.lower()
