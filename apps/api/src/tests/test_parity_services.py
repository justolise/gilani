"""
Tests for legacy-to-modern parity:
- GET /v1/admin/payments/stuck-check (Stuck payments check)
- POST /v1/notifications/digest (Weekly study digest)
- POST /v1/notifications/email (Targeted email dispatch)
- POST /v1/settings/events (Settings audit events)
- SMSService phone normalization & mock dispatch
- ZapierService escalation webhook & HMAC signing
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from api.auth.provisioning import AuthenticatedPrincipal
from api.db.models.commerce import Payment
from api.db.models.identity import User, UserProfile, UserSettings
from api.main import app
from api.services.sms_service import SMSService
from api.services.zapier_service import ZapierService


@pytest.fixture
def test_app():
    return app


@pytest.fixture
def admin_principal() -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email="admin@gilaniai.site",
        roles=("admin",),
        status="active",
    )


@pytest.fixture
def teacher_principal() -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email="teacher@gilaniai.site",
        roles=("teacher",),
        status="active",
    )


@pytest.fixture
def student_principal() -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email="student@gilaniai.site",
        roles=("student",),
        status="active",
    )


# ─────────────────────────────────────────────────────────────────────────────
# 1. Stuck Payments Check Tests
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_stuck_payments_check_empty(test_app, admin_principal):
    from api.auth.guards import require_admin
    from api.core.dependencies import get_db

    mock_res = MagicMock()
    mock_res.all.return_value = []
    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(return_value=mock_res)

    test_app.dependency_overrides[require_admin] = lambda: admin_principal
    test_app.dependency_overrides[get_db] = lambda: mock_db

    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/v1/admin/payments/stuck-check?older_than_minutes=30")

    assert res.status_code == 200
    data = res.json()
    assert data["ok"] is True
    assert data["stuck_count"] == 0
    assert data["payments"] == []


@pytest.mark.asyncio
async def test_stuck_payments_check_finds_stuck(test_app, admin_principal):
    from api.auth.guards import require_admin
    from api.core.dependencies import get_db

    user_id = uuid.uuid4()
    payment_id = uuid.uuid4()
    p = Payment(
        id=payment_id,
        user_id=user_id,
        idempotency_key="idemp_1",
        amount_kes=500,
        plan_key="pro",
        status="pending",
        checkout_request_id="ws_CO_123",
        created_at=datetime.now(UTC) - timedelta(minutes=45),
    )
    u = User(id=user_id, email="stuck@example.com")
    prof = UserProfile(user_id=user_id, display_name="Stuck Student")

    mock_res = MagicMock()
    mock_res.all.return_value = [(p, u, prof)]
    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(return_value=mock_res)

    test_app.dependency_overrides[require_admin] = lambda: admin_principal
    test_app.dependency_overrides[get_db] = lambda: mock_db

    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/v1/admin/payments/stuck-check?older_than_minutes=30")

    assert res.status_code == 200
    data = res.json()
    assert data["stuck_count"] == 1
    assert data["payments"][0]["id"] == str(payment_id)
    assert data["payments"][0]["user_email"] == "stuck@example.com"
    assert data["payments"][0]["user_display_name"] == "Stuck Student"


# ─────────────────────────────────────────────────────────────────────────────
# 2. Weekly Digest Cron Endpoint Tests
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_digest_requires_valid_cron_secret(test_app):
    with patch("api.core.config.settings.cron_secret", "test_secret_123"):
        transport = ASGITransport(app=test_app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # Missing header
            res = await client.post("/v1/notifications/digest")
            assert res.status_code == 401

            # Invalid header
            res = await client.post(
                "/v1/notifications/digest",
                headers={"Authorization": "Bearer wrong_secret"},
            )
            assert res.status_code == 401


@pytest.mark.asyncio
async def test_digest_dispatch_success(test_app):
    from api.core.dependencies import get_db

    user_id = uuid.uuid4()
    u = User(id=user_id, email="student@digest.test")
    prof = UserProfile(user_id=user_id, display_name="Digest Student")
    settings_row = UserSettings(
        user_id=user_id,
        custom_preferences={"notificationsDigest": True},
    )

    mock_res = MagicMock()
    mock_res.all.return_value = [(u, prof, settings_row)]
    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(return_value=mock_res)
    mock_db.scalar = AsyncMock(return_value=7)

    test_app.dependency_overrides[get_db] = lambda: mock_db

    send_patch = patch("api.services.email_service.EmailService.send_email", new_callable=AsyncMock)
    with (
        patch("api.core.config.settings.cron_secret", "test_cron_secret"),
        send_patch as mock_send,
    ):
        mock_send.return_value = True
        transport = ASGITransport(app=test_app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            res = await client.post(
                "/v1/notifications/digest",
                headers={"Authorization": "Bearer test_cron_secret"},
            )

    assert res.status_code == 200
    data = res.json()
    assert data["ok"] is True
    assert data["sent"] == 1
    assert data["total_eligible"] == 1


# ─────────────────────────────────────────────────────────────────────────────
# 3. Targeted Notification Email Tests
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_teacher_reply_email_dispatch(test_app, teacher_principal):
    from api.auth.dependencies import get_current_principal
    from api.core.dependencies import get_db

    target_id = uuid.uuid4()
    escalation_id = uuid.uuid4()
    target_user = User(id=target_id, email="recipient@test.com")
    target_prof = UserProfile(user_id=target_id, display_name="Recipient Student")

    mock_user_res = MagicMock()
    mock_user_res.scalar_one_or_none.return_value = target_user
    mock_prof_res = MagicMock()
    mock_prof_res.scalar_one_or_none.return_value = target_prof

    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(side_effect=[mock_user_res, mock_prof_res])
    mock_db.scalar = AsyncMock(return_value=escalation_id)

    test_app.dependency_overrides[get_current_principal] = lambda: teacher_principal
    test_app.dependency_overrides[get_db] = lambda: mock_db

    send_patch = patch("api.services.email_service.EmailService.send_email", new_callable=AsyncMock)
    with send_patch as mock_send:
        mock_send.return_value = True
        transport = ASGITransport(app=test_app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            res = await client.post(
                "/v1/notifications/email",
                json={
                    "target_user_id": str(target_id),
                    "type": "teacher_reply",
                    "escalation_id": str(escalation_id),
                    "payload": {
                        "teacher_name": "Mr. Kamau",
                        "thread_title": "Quadratic Equations",
                        "preview_text": "Here is how to factorise the quadratic equation...",
                        "thread_url": "/tutor/123",
                    },
                },
            )

    assert res.status_code == 200
    assert res.json()["ok"] is True
    assert mock_send.await_count == 1


# ─────────────────────────────────────────────────────────────────────────────
# 4. Settings Events (Audit) Tests
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_settings_events_records_audit_with_consent(test_app, student_principal):
    from api.auth.dependencies import get_current_principal
    from api.core.dependencies import get_db

    settings_row = UserSettings(user_id=student_principal.user_id, analytics_consent=True)

    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    mock_repo = AsyncMock()
    mock_repo.get_or_create_settings.return_value = settings_row

    test_app.dependency_overrides[get_current_principal] = lambda: student_principal
    test_app.dependency_overrides[get_db] = lambda: mock_db

    patch_path = "api.db.repositories.identity_repository.IdentityRepository.get_or_create_settings"
    with patch(patch_path, return_value=settings_row):
        transport = ASGITransport(app=test_app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            res = await client.post(
                "/v1/settings/events",
                json={"action": "settings.theme_toggled", "payload": {"theme": "dark"}},
            )

    assert res.status_code == 200
    assert res.json()["ok"] is True
    assert res.json()["ignored"] is None


@pytest.mark.asyncio
async def test_settings_events_ignored_when_consent_revoked(test_app, student_principal):
    from api.auth.dependencies import get_current_principal
    from api.core.dependencies import get_db

    settings_row = UserSettings(user_id=student_principal.user_id, analytics_consent=False)

    test_app.dependency_overrides[get_current_principal] = lambda: student_principal
    test_app.dependency_overrides[get_db] = lambda: AsyncMock()

    patch_path = "api.db.repositories.identity_repository.IdentityRepository.get_or_create_settings"
    with patch(patch_path, return_value=settings_row):
        transport = ASGITransport(app=test_app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            res = await client.post(
                "/v1/settings/events",
                json={"action": "settings.analytics_toggled", "payload": {}},
            )

    assert res.status_code == 200
    assert res.json()["ok"] is True
    assert res.json()["ignored"] == "consent_revoked"


# ─────────────────────────────────────────────────────────────────────────────
# 5. Africa's Talking SMS Service Unit Tests
# ─────────────────────────────────────────────────────────────────────────────


def test_sms_service_phone_normalization():
    svc = SMSService()
    assert svc.normalize_phone("0712345678") == "+254712345678"
    assert svc.normalize_phone("254712345678") == "+254712345678"
    assert svc.normalize_phone("+254712345678") == "+254712345678"
    assert svc.normalize_phone("712345678") == "+254712345678"


@pytest.mark.asyncio
async def test_sms_service_skipped_without_api_key():
    svc = SMSService(api_key="")
    success = await svc.send_sms("0712345678", "Test SMS message")
    assert success is False


# ─────────────────────────────────────────────────────────────────────────────
# 6. Zapier Service Unit Tests
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_zapier_service_skipped_without_webhook_url():
    svc = ZapierService(webhook_url="")
    success = await svc.trigger_escalation_webhook(
        escalation_id=uuid.uuid4(),
        student_id=uuid.uuid4(),
        student_name="Student",
        student_email="student@test.com",
        thread_id=uuid.uuid4(),
        thread_title="Help with Physics",
        reason="Need explanation",
        escalated_message="Can you explain Lenz's law?",
    )
    assert success is False
