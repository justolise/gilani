"""Admin account status and audit-log API contract tests."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from api.auth.guards import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db
from api.db.models.audit import AuditLog
from api.db.models.communications import Notification
from api.db.models.identity import SchoolMembership, TeacherStudentAssignment, User
from api.main import app


def _admin() -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email="admin@gilaniai.site",
        roles=("admin",),
        status="active",
    )


def _result(*, scalar=None, scalars=None):
    result = MagicMock()
    result.scalar_one.return_value = scalar
    result.scalar_one_or_none.return_value = scalar
    result.scalars.return_value.all.return_value = scalars or []
    return result


async def _request_with_admin_overrides(method, path, db, admin, **kwargs):
    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_current_principal] = lambda: admin
    app.dependency_overrides[get_db] = lambda: db
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            return await client.request(method, path, **kwargs)
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)


@pytest.mark.asyncio
async def test_admin_can_suspend_user_and_revoke_relationships_and_sessions():
    admin = _admin()
    user_id = uuid.uuid4()
    user = User(
        id=user_id,
        email="learner@example.test",
        status="active",
        tokens_valid_after=None,
    )
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            _result(scalar=user),
            _result(scalars=["student"]),
            _result(scalars=[]),
            _result(scalars=[]),
        ]
    )
    db.commit = AsyncMock()

    response = await _request_with_admin_overrides(
        "PATCH",
        f"/v1/admin/users/{user_id}/status",
        db,
        admin,
        json={"status": "suspended", "reason": "Verified account abuse report"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["previous_status"] == "active"
    assert payload["new_status"] == "suspended"
    assert payload["revoked_assignments"] == 0
    assert payload["revoked_memberships"] == 0
    assert user.status == "suspended"
    assert user.tokens_valid_after is not None
    db.commit.assert_awaited_once()
    audit_events = [call.args[0] for call in db.add.call_args_list]
    assert any(item.action == "admin.user.status_updated" for item in audit_events)


@pytest.mark.asyncio
async def test_admin_cannot_suspend_themselves():
    admin = _admin()
    db = MagicMock()
    db.execute = AsyncMock()
    db.commit = AsyncMock()

    response = await _request_with_admin_overrides(
        "PATCH",
        f"/v1/admin/users/{admin.user_id}/status",
        db,
        admin,
        json={"status": "suspended", "reason": "Testing self-suspension guard"},
    )

    assert response.status_code == 400
    db.execute.assert_not_awaited()
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_admin_cannot_suspend_the_final_administrator():
    admin = _admin()
    user_id = uuid.uuid4()
    user = User(id=user_id, email="last-admin@example.test", status="active")
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            _result(scalar=user),
            _result(scalars=["admin"]),
            _result(scalar=1),
        ]
    )
    db.commit = AsyncMock()

    response = await _request_with_admin_overrides(
        "PATCH",
        f"/v1/admin/users/{user_id}/status",
        db,
        admin,
        json={"status": "suspended", "reason": "Testing final administrator guard"},
    )

    assert response.status_code == 400
    assert user.status == "active"
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_admin_can_reactivate_user_without_restoring_old_relationships():
    admin = _admin()
    user_id = uuid.uuid4()
    revoked_at = datetime.now(UTC)
    user = User(
        id=user_id,
        email="learner@example.test",
        status="suspended",
        tokens_valid_after=revoked_at,
    )
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            _result(scalar=user),
            _result(scalars=["student"]),
        ]
    )
    db.commit = AsyncMock()

    response = await _request_with_admin_overrides(
        "PATCH",
        f"/v1/admin/users/{user_id}/status",
        db,
        admin,
        json={"status": "active", "reason": "Suspension review completed"},
    )

    assert response.status_code == 200
    assert response.json()["new_status"] == "active"
    assert user.status == "active"
    assert user.tokens_valid_after == revoked_at
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_admin_audit_log_list_redacts_unapproved_metadata():
    admin = _admin()
    log = AuditLog(
        id=uuid.uuid4(),
        actor_id=admin.user_id,
        action="admin.user.status_updated",
        subject_id=uuid.uuid4(),
        request_id="request-123",
        metadata_={
            "reason": "Verified account abuse report",
            "new_status": "suspended",
            "email": "learner@example.test",
            "password": "never-return-this",
            "prompt": "private student content",
            "total_tokens": 450,
        },
        created_at=datetime.now(UTC),
    )
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            _result(scalar=1),
            _result(scalars=[log]),
        ]
    )

    response = await _request_with_admin_overrides(
        "GET",
        "/v1/admin/audit-logs",
        db,
        admin,
        params={"action": "admin.user.status_updated", "limit": 20, "offset": 0},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 1
    item = payload["items"][0]
    assert item["action"] == "admin.user.status_updated"
    assert item["metadata"]["reason"] == "Verified account abuse report"
    assert item["metadata"]["new_status"] == "suspended"
    assert item["metadata"]["total_tokens"] == 450
    assert "email" not in item["metadata"]
    assert "password" not in item["metadata"]
    assert "prompt" not in item["metadata"]


@pytest.mark.asyncio
async def test_suspending_teacher_revokes_relationships_and_school_memberships():
    admin = _admin()
    teacher_id = uuid.uuid4()
    student_id = uuid.uuid4()
    school_id = uuid.uuid4()
    now = datetime.now(UTC)
    user = User(id=teacher_id, email="teacher@example.test", status="active")
    assignment = TeacherStudentAssignment(
        id=uuid.uuid4(),
        teacher_id=teacher_id,
        student_id=student_id,
        school_id=school_id,
        requested_by=teacher_id,
        status="active",
        accepted_at=now,
    )
    membership = SchoolMembership(
        id=uuid.uuid4(),
        school_id=school_id,
        user_id=teacher_id,
        member_role="teacher",
        status="active",
    )
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            _result(scalar=user),
            _result(scalars=["teacher"]),
            _result(scalars=[assignment]),
            _result(scalars=[membership]),
        ]
    )
    db.commit = AsyncMock()

    response = await _request_with_admin_overrides(
        "PATCH",
        f"/v1/admin/users/{teacher_id}/status",
        db,
        admin,
        json={"status": "suspended", "reason": "Verified safeguarding investigation"},
    )

    assert response.status_code == 200
    assert response.json()["revoked_assignments"] == 1
    assert response.json()["revoked_memberships"] == 1
    assert assignment.status == "revoked"
    assert assignment.ended_at is not None
    assert membership.status == "revoked"
    assert membership.reviewed_by == admin.user_id
    assert membership.review_note == "Verified safeguarding investigation"

    added = [call.args[0] for call in db.add.call_args_list]
    assert any(isinstance(item, Notification) and item.user_id == student_id for item in added)
    audit = next(item for item in added if isinstance(item, AuditLog))
    assert audit.metadata_["revoked_assignments"] == 1
    assert audit.metadata_["revoked_memberships"] == 1


@pytest.mark.asyncio
async def test_audit_log_rejects_inverted_date_range():
    admin = _admin()
    db = MagicMock()
    db.execute = AsyncMock()

    response = await _request_with_admin_overrides(
        "GET",
        "/v1/admin/audit-logs",
        db,
        admin,
        params={
            "start_at": "2026-12-28T12:00:00Z",
            "end_at": "2026-12-27T12:00:00Z",
        },
    )

    assert response.status_code == 400
    db.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_teacher_cannot_read_admin_audit_logs():
    teacher = AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email="teacher@example.test",
        roles=("teacher",),
        status="active",
    )
    db = MagicMock()
    db.execute = AsyncMock()
    db.commit = AsyncMock()

    response = await _request_with_admin_overrides(
        "GET",
        "/v1/admin/audit-logs",
        db,
        teacher,
    )

    assert response.status_code == 403
    db.execute.assert_not_awaited()
    db.commit.assert_not_awaited()

@pytest.mark.parametrize(
    "path",
    [
        "/v1/admin/reports/activity",
        "/v1/admin/notification-health",
    ],
)
@pytest.mark.asyncio
async def test_non_admin_cannot_access_admin_operational_reports(path):
    teacher = AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email="teacher@example.test",
        roles=("teacher",),
        status="active",
    )
    db = MagicMock()
    db.execute = AsyncMock()
    db.scalar = AsyncMock()

    response = await _request_with_admin_overrides(
        "GET",
        path,
        db,
        teacher,
    )

    assert response.status_code == 403
    db.execute.assert_not_awaited()
    db.scalar.assert_not_awaited()

