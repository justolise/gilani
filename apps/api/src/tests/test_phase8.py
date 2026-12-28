"""
Unit and route tests for Phase 8:
- Admin routes (/v1/admin/*) with RoleGuard('admin') RBAC protection
- Contact form submission (/v1/contact) with transactional outbox events
- Newsletter subscription (/v1/newsletter/subscribe) with upsert and outbox events
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db, get_redis
from api.db.models.communications import ContactMessage, NewsletterSubscriber
from api.db.models.identity import User, UserProfile
from api.main import app

ADMIN_ID = uuid.UUID("88888888-8888-8888-8888-888888888888")
STUDENT_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
TARGET_USER_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")

ADMIN_PRINCIPAL = AuthenticatedPrincipal(
    user_id=ADMIN_ID,
    email="admin@example.com",
    roles=("admin",),
    status="active",
)

STUDENT_PRINCIPAL = AuthenticatedPrincipal(
    user_id=STUDENT_ID,
    email="student@example.com",
    roles=("student",),
    status="active",
)


def _setup_client(
    principal: AuthenticatedPrincipal | None = ADMIN_PRINCIPAL,
    mock_session: MagicMock | None = None,
    mock_redis: MagicMock | None = None,
) -> TestClient:
    if mock_session is None:
        mock_session = MagicMock(spec=AsyncSession)
        mock_session.commit = AsyncMock()
        mock_session.flush = AsyncMock()
        mock_session.add = MagicMock()
        mock_res = MagicMock()
        mock_res.scalar.return_value = 1
        mock_res.scalar_one_or_none.return_value = None
        mock_res.scalars.return_value.all.return_value = []
        mock_res.all.return_value = []
        mock_res.first.return_value = None
        mock_session.execute = AsyncMock(return_value=mock_res)

    async def _stub_db():
        yield mock_session

    app.dependency_overrides[get_db] = _stub_db

    if principal is not None:
        app.dependency_overrides[get_current_principal] = lambda: principal
    else:
        app.dependency_overrides.pop(get_current_principal, None)

    if mock_redis is not None:
        app.dependency_overrides[get_redis] = lambda: mock_redis
    else:
        app.dependency_overrides[get_redis] = lambda: None

    return TestClient(app)


# ---------------------------------------------------------------------------
# Admin RBAC & Route Tests
# ---------------------------------------------------------------------------


def test_admin_users_forbidden_for_student():
    """Non-admin users cannot access admin endpoints."""
    client = _setup_client(principal=STUDENT_PRINCIPAL)
    resp = client.get("/v1/admin/users")
    assert resp.status_code == 403


def test_admin_users_list_success():
    """Admin can list users with profiles and conversation stats."""
    mock_session = MagicMock(spec=AsyncSession)
    mock_session.commit = AsyncMock()
    mock_session.flush = AsyncMock()

    now = datetime.now(UTC)
    mock_user = User(
        id=TARGET_USER_ID,
        email="testuser@example.com",
        status="active",
        created_at=now,
    )
    mock_profile = UserProfile(
        user_id=TARGET_USER_ID,
        display_name="Test User",
        curriculum="CBC",
        grade_level="Grade 8",
        created_at=now,
    )

    # First call: total count -> scalar() = 1
    count_res = MagicMock()
    count_res.scalar.return_value = 1

    # Second call: users query -> all() = [(mock_user, mock_profile)]
    users_res = MagicMock()
    users_res.all.return_value = [(mock_user, mock_profile)]

    # Third call: roles -> all() = [(TARGET_USER_ID, "student")]
    roles_res = MagicMock()
    roles_res.all.return_value = [(TARGET_USER_ID, "student")]

    # Fourth call: convos -> all() = [(TARGET_USER_ID, 3)]
    convos_res = MagicMock()
    convos_res.all.return_value = [(TARGET_USER_ID, 3)]

    # Fifth call: active subscriptions -> all() = [(TARGET_USER_ID, "pro", None)]
    subs_res = MagicMock()
    subs_res.all.return_value = [(TARGET_USER_ID, "pro", None)]

    mock_session.execute = AsyncMock(
        side_effect=[count_res, users_res, roles_res, convos_res, subs_res]
    )

    client = _setup_client(principal=ADMIN_PRINCIPAL, mock_session=mock_session)
    resp = client.get("/v1/admin/users")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 1
    assert len(data["users"]) == 1
    assert data["users"][0]["email"] == "testuser@example.com"
    assert data["users"][0]["role"] == "student"
    assert data["users"][0]["plan_key"] == "pro"
    assert data["users"][0]["conversation_count"] == 3


def test_admin_promote_user_to_pro_plan():
    """Admin can manually promote a user to the Pro plan."""
    mock_session = AsyncMock(spec=AsyncSession)
    mock_session.add = MagicMock()
    mock_session.commit = AsyncMock()

    user_res = MagicMock()
    user_res.scalar_one_or_none.return_value = MagicMock(id=TARGET_USER_ID)
    subs_res = MagicMock()
    subs_res.scalars.return_value.all.return_value = []
    mock_session.execute = AsyncMock(side_effect=[user_res, subs_res])

    client = _setup_client(principal=ADMIN_PRINCIPAL, mock_session=mock_session)
    resp = client.patch(
        f"/v1/admin/users/{TARGET_USER_ID}/plan",
        json={"plan_key": "pro", "duration_days": 30},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["plan_key"] == "pro"
    assert data["user_id"] == str(TARGET_USER_ID)
    assert data["expires_at"] is not None


def test_admin_broadcast_to_digest_and_notification_subscribers():
    """Admin can send inbox messages to notification/weekly-digest subscribers."""
    mock_session = AsyncMock(spec=AsyncSession)
    mock_session.add = MagicMock()
    mock_session.commit = AsyncMock()

    user_digest = MagicMock(id=TARGET_USER_ID, email="digest@example.com")
    settings_digest = MagicMock(custom_preferences={"notificationsDigest": True})
    user_unsub = MagicMock(id=uuid.uuid4(), email="unsub@example.com")
    settings_unsub = MagicMock(custom_preferences={})

    rows_res = MagicMock()
    rows_res.all.return_value = [(user_digest, settings_digest), (user_unsub, settings_unsub)]
    mock_session.execute = AsyncMock(return_value=rows_res)

    client = _setup_client(principal=ADMIN_PRINCIPAL, mock_session=mock_session)
    resp = client.post(
        "/v1/admin/notifications/broadcast",
        json={
            "audience": "weekly_digest",
            "title": "Term Revision Update",
            "body": "New KCSE practice sets are available in your workspace.",
            "send_email": False,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert data["audience"] == "weekly_digest"
    assert data["recipients_count"] == 1
    assert data["emails_sent"] == 0


def test_admin_cannot_revoke_own_admin():
    """Admin cannot remove their own admin role."""
    mock_session = MagicMock(spec=AsyncSession)
    mock_session.commit = AsyncMock()
    active_admin_result = MagicMock()
    active_admin_result.scalar_one_or_none.return_value = ADMIN_ID
    mock_session.execute = AsyncMock(
        side_effect=[MagicMock(), active_admin_result]
    )
    client = _setup_client(principal=ADMIN_PRINCIPAL, mock_session=mock_session)
    resp = client.patch(
        f"/v1/admin/users/{ADMIN_ID}/role",
        json={"role": "student", "reason": "Testing final administrator protection."},
    )
    assert resp.status_code == 400


def test_admin_update_target_user_role_success():
    """Admin can promote a user to teacher with audit logging."""
    mock_session = MagicMock(spec=AsyncSession)
    mock_session.commit = AsyncMock()
    mock_session.flush = AsyncMock()
    mock_session.add = MagicMock()

    mock_user = User(
        id=TARGET_USER_ID,
        email="target@example.com",
        status="active",
        created_at=datetime.now(UTC),
    )

    user_res = MagicMock()
    user_res.scalar_one_or_none.return_value = mock_user

    role_res = MagicMock()
    role_res.scalars.return_value.all.return_value = [MagicMock(role_key="student")]
    teacher_profile_res = MagicMock()
    teacher_profile_res.scalar_one_or_none.return_value = TARGET_USER_ID
    student_assignments_res = MagicMock()
    student_assignments_res.scalars.return_value.all.return_value = []
    student_memberships_res = MagicMock()
    student_memberships_res.scalars.return_value.all.return_value = []
    insert_role_res = MagicMock()
    insert_user_role_res = MagicMock()

    mock_session.execute = AsyncMock(
        side_effect=[
            MagicMock(),
            MagicMock(),
            user_res,
            role_res,
            teacher_profile_res,
            student_assignments_res,
            student_memberships_res,
            insert_role_res,
            insert_user_role_res,
        ]
    )

    client = _setup_client(principal=ADMIN_PRINCIPAL, mock_session=mock_session)
    resp = client.patch(
        f"/v1/admin/users/{TARGET_USER_ID}/role",
        json={"role": "teacher", "reason": "Promoted to instructor"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["previous_role"] == "student"
    assert data["new_role"] == "teacher"
    assert mock_session.commit.called


def test_admin_list_escalations_success():
    """Admin can query escalations across all users."""
    mock_session = MagicMock(spec=AsyncSession)
    esc_res = MagicMock()
    esc_res.all.return_value = []
    mock_session.execute = AsyncMock(return_value=esc_res)

    client = _setup_client(principal=ADMIN_PRINCIPAL, mock_session=mock_session)
    resp = client.get("/v1/admin/escalations")
    assert resp.status_code == 200
    assert resp.json() == []


def test_admin_list_payments_success():
    """Admin can query all payments."""
    mock_session = MagicMock(spec=AsyncSession)
    pay_res = MagicMock()
    pay_res.all.return_value = []
    mock_session.execute = AsyncMock(return_value=pay_res)

    client = _setup_client(principal=ADMIN_PRINCIPAL, mock_session=mock_session)
    resp = client.get("/v1/admin/payments")
    assert resp.status_code == 200
    assert resp.json() == []


def test_admin_get_platform_stats():
    """Admin can query platform totals."""
    mock_session = MagicMock(spec=AsyncSession)
    c1 = MagicMock()
    c1.scalar.return_value = 10  # convos
    c2 = MagicMock()
    c2.scalar.return_value = 55  # msgs
    c3 = MagicMock()
    c3.scalar.return_value = 12  # notes
    c4 = MagicMock()
    c4.scalar.return_value = 4  # escs
    c5 = MagicMock()
    c5.scalar.return_value = 1  # open escs

    mock_session.execute = AsyncMock(side_effect=[c1, c2, c3, c4, c5])

    client = _setup_client(principal=ADMIN_PRINCIPAL, mock_session=mock_session)
    resp = client.get("/v1/admin/stats")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_conversations"] == 10
    assert data["total_messages"] == 55
    assert data["total_notes"] == 12
    assert data["total_escalations"] == 4
    assert data["open_escalations"] == 1


def test_admin_reset_user_rate_limits():
    """Admin can reset rate limits for a user."""
    mock_redis = MagicMock()
    mock_redis.delete = AsyncMock()

    mock_session = MagicMock(spec=AsyncSession)
    mock_session.commit = AsyncMock()
    mock_session.add = MagicMock()

    client = _setup_client(
        principal=ADMIN_PRINCIPAL,
        mock_session=mock_session,
        mock_redis=mock_redis,
    )
    resp = client.post(f"/v1/admin/rate-limits/{TARGET_USER_ID}/reset")
    assert resp.status_code == 200
    assert mock_redis.delete.called
    assert mock_session.commit.called


def test_admin_contact_messages_and_subscribers():
    """Admin can list contact messages and newsletter subscribers."""
    now = datetime.now(UTC)
    mock_msg = ContactMessage(
        id=uuid.uuid4(),
        name="John Doe",
        email="john@example.com",
        message="Hello",
        created_at=now,
    )
    mock_sub = NewsletterSubscriber(
        id=uuid.uuid4(),
        email="sub@example.com",
        subscribed=True,
        created_at=now,
    )

    mock_session = MagicMock(spec=AsyncSession)
    res_msg = MagicMock()
    res_msg.scalars.return_value.all.return_value = [mock_msg]
    res_sub = MagicMock()
    res_sub.scalars.return_value.all.return_value = [mock_sub]

    mock_session.execute = AsyncMock(side_effect=[res_msg, res_sub])

    client = _setup_client(principal=ADMIN_PRINCIPAL, mock_session=mock_session)

    resp1 = client.get("/v1/admin/contact-messages")
    assert resp1.status_code == 200
    assert len(resp1.json()) == 1
    assert resp1.json()[0]["email"] == "john@example.com"

    resp2 = client.get("/v1/admin/newsletter-subscribers")
    assert resp2.status_code == 200
    assert len(resp2.json()) == 1
    assert resp2.json()[0]["email"] == "sub@example.com"


# ---------------------------------------------------------------------------
# Public Communications Tests
# ---------------------------------------------------------------------------


def test_contact_submit_success():
    """Public user can submit a contact inquiry, creating an outbox event."""
    mock_session = MagicMock(spec=AsyncSession)
    mock_session.commit = AsyncMock()
    mock_session.add = MagicMock()

    client = _setup_client(principal=None, mock_session=mock_session)
    resp = client.post(
        "/v1/contact",
        json={
            "name": "Jane Student",
            "email": "jane@example.com",
            "subject": "Question about CBC Grade 9",
            "category": "curriculum",
            "message": "When will Grade 9 material be available?",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert "id" in data
    assert mock_session.commit.called
    assert mock_session.add.call_count == 2  # ContactMessage + OutboxEvent


def test_contact_submit_invalid_email_rejects():
    """Malformed email in contact form is rejected."""
    client = _setup_client(principal=None)
    resp = client.post(
        "/v1/contact",
        json={
            "name": "Jane Student",
            "email": "not-an-email",
            "message": "Hello",
        },
    )
    assert resp.status_code == 422


def test_newsletter_subscribe_success():
    """Public user can subscribe to newsletter, creating an outbox event."""
    mock_session = MagicMock(spec=AsyncSession)
    mock_session.commit = AsyncMock()
    mock_session.add = MagicMock()

    sub_id = uuid.uuid4()
    upsert_res = MagicMock()
    upsert_res.first.return_value = (sub_id, "subscriber@example.com", True)
    mock_session.execute = AsyncMock(return_value=upsert_res)

    client = _setup_client(principal=None, mock_session=mock_session)
    resp = client.post(
        "/v1/newsletter/subscribe",
        json={"email": "subscriber@example.com"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["email"] == "subscriber@example.com"
    assert data["subscribed"] is True
    assert mock_session.commit.called


def test_newsletter_subscribe_invalid_email_rejects():
    """Malformed email in newsletter form is rejected."""
    client = _setup_client(principal=None)
    resp = client.post(
        "/v1/newsletter/subscribe",
        json={"email": "invalid-email"},
    )
    assert resp.status_code == 422
