from __future__ import annotations

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import ValidationError
from sqlalchemy.dialects import postgresql

from api.api.v1.admin import update_user_role
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.errors import BadRequestError, ConflictError, ForbiddenError
from api.db.models.audit import AuditLog
from api.db.models.identity import UserRoleHistory
from api.schemas.admin import UpdateUserRoleRequest
from api.services.school_membership_service import SchoolMembershipService
from api.services.teacher_admin_service import TeacherAdminService


def _result(*, scalar=None, value=None, rows=None):
    result = MagicMock()
    result.scalar_one.return_value = scalar
    result.scalar_one_or_none.return_value = value
    result.scalars.return_value.all.return_value = rows or []
    return result


@pytest.mark.asyncio
async def test_role_change_locks_active_admin_rows_before_final_admin_check():
    actor_id = uuid.uuid4()
    target_id = uuid.uuid4()
    target_admin_role = SimpleNamespace(
        user_id=target_id,
        role_key="admin",
        revoked_at=None,
    )
    target_user = SimpleNamespace(id=target_id)

    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            MagicMock(),
            _result(value=SimpleNamespace(id=actor_id)),
            _result(value=target_user),
            _result(rows=[target_admin_role]),
            _result(rows=[target_admin_role]),
        ]
    )
    db.commit = AsyncMock()

    actor = AuthenticatedPrincipal(
        user_id=actor_id,
        email="admin@example.test",
        roles=("admin",),
        status="active",
    )

    with pytest.raises(BadRequestError, match="final active administrator"):
        await update_user_role(
            target_id,
            UpdateUserRoleRequest(
                role="student",
                reason="Administrator access is no longer required.",
            ),
            principal=actor,
            db=db,
        )

    admin_lock_statement = db.execute.await_args_list[4].args[0]
    compiled = str(
        admin_lock_statement.compile(
            dialect=postgresql.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )
    assert "FROM identity.user_roles" in compiled or "FROM user_roles" in compiled
    assert "role_key = 'admin'" in compiled
    assert "revoked_at IS NULL" in compiled
    assert "JOIN identity.users" in compiled
    assert "status = 'active'" in compiled
    assert "email_verified_at IS NOT NULL" in compiled
    assert "FOR UPDATE" in compiled
    role_lock_statement = db.execute.await_args_list[0].args[0]
    role_lock_sql = str(
        role_lock_statement.compile(
            dialect=postgresql.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )
    assert "pg_advisory_xact_lock" in role_lock_sql
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_role_change_persists_the_supplied_audit_reason():
    actor_id = uuid.uuid4()
    target_id = uuid.uuid4()
    target_user = SimpleNamespace(id=target_id)

    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            MagicMock(),
            _result(value=SimpleNamespace(id=actor_id)),
            _result(value=target_user),
            _result(rows=[]),
            MagicMock(),
            MagicMock(),
        ]
    )
    db.add = MagicMock()
    db.commit = AsyncMock()

    actor = AuthenticatedPrincipal(
        user_id=actor_id,
        email="admin@example.test",
        roles=("admin",),
        status="active",
    )

    with patch("api.api.v1.admin.invalidate_principal_cache"):
        await update_user_role(
            target_id,
            UpdateUserRoleRequest(
                role="admin",
                reason="Approved administrator access after verification.",
            ),
            principal=actor,
            db=db,
        )

    added = [call.args[0] for call in db.add.call_args_list]
    history = next(item for item in added if isinstance(item, UserRoleHistory))
    audit = next(item for item in added if isinstance(item, AuditLog))
    assert history.reason == "Approved administrator access after verification."
    assert audit.metadata_["reason"] == "Approved administrator access after verification."
    db.commit.assert_awaited_once()


def test_role_change_request_rejects_missing_or_blank_reason():
    with pytest.raises(ValidationError):
        UpdateUserRoleRequest.model_validate({"role": "teacher"})

    with pytest.raises(ValidationError, match="reason is required"):
        UpdateUserRoleRequest(role="teacher", reason="   ")


@pytest.mark.asyncio
async def test_role_change_rejects_an_actor_demoted_while_waiting_for_lock():
    actor_id = uuid.uuid4()
    target_id = uuid.uuid4()

    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            MagicMock(),
            _result(value=None),
        ]
    )
    db.commit = AsyncMock()

    actor = AuthenticatedPrincipal(
        user_id=actor_id,
        email="admin@example.test",
        roles=("admin",),
        status="active",
    )

    with pytest.raises(ForbiddenError, match="Administrator access is no longer active"):
        await update_user_role(
            target_id,
            UpdateUserRoleRequest(
                role="student",
                reason="Administrator access is no longer required.",
            ),
            principal=actor,
            db=db,
        )

    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_suspended_admin_role_does_not_count_as_an_active_admin():
    actor_id = uuid.uuid4()
    target_id = uuid.uuid4()
    target_user = SimpleNamespace(id=target_id)
    target_admin_role = SimpleNamespace(
        user_id=target_id,
        role_key="admin",
        revoked_at=None,
    )
    active_actor_role = SimpleNamespace(
        user_id=actor_id,
        role_key="admin",
        revoked_at=None,
    )

    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            MagicMock(),
            _result(value=SimpleNamespace(id=actor_id)),
            _result(value=target_user),
            _result(rows=[target_admin_role]),
            _result(rows=[active_actor_role]),
            MagicMock(),
            MagicMock(),
        ]
    )
    db.add = MagicMock()
    db.commit = AsyncMock()

    actor = AuthenticatedPrincipal(
        user_id=actor_id,
        email="admin@example.test",
        roles=("admin",),
        status="active",
    )

    with patch("api.api.v1.admin.invalidate_principal_cache"):
        response = await update_user_role(
            target_id,
            UpdateUserRoleRequest(
                role="student",
                reason="Remove suspended administrator access.",
            ),
            principal=actor,
            db=db,
        )

    assert response.new_role == "student"
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_teacher_admin_review_rejects_actor_demoted_while_waiting_for_lock():
    actor_id = uuid.uuid4()
    db = MagicMock()
    db.execute = AsyncMock(side_effect=[MagicMock(), _result(value=None)])
    principal = AuthenticatedPrincipal(
        user_id=actor_id,
        email="admin@example.test",
        roles=("admin",),
        status="active",
    )

    with pytest.raises(ForbiddenError, match="Administrator access is no longer active"):
        await TeacherAdminService(db)._lock_and_verify_admin(principal)

    lock_statement = db.execute.await_args_list[0].args[0]
    compiled = str(
        lock_statement.compile(
            dialect=postgresql.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )
    assert "pg_advisory_xact_lock" in compiled
    authority_statement = db.execute.await_args_list[1].args[0]
    authority_sql = str(
        authority_statement.compile(
            dialect=postgresql.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )
    assert "role_key = 'admin'" in authority_sql
    assert "revoked_at IS NULL" in authority_sql
    assert "status = 'active'" in authority_sql
    assert "email_verified_at IS NOT NULL" in authority_sql
    assert "FOR UPDATE" in authority_sql


@pytest.mark.asyncio
async def test_school_membership_review_rejects_demoted_admin():
    actor_id = uuid.uuid4()
    db = MagicMock()
    db.execute = AsyncMock(side_effect=[MagicMock(), _result(value=None)])
    principal = AuthenticatedPrincipal(
        user_id=actor_id,
        email="admin@example.test",
        roles=("admin",),
        status="active",
    )

    with pytest.raises(ForbiddenError, match="Administrator access is no longer active"):
        await SchoolMembershipService(db)._lock_and_verify_admin(principal)

    assert db.execute.await_count == 2


@pytest.mark.asyncio
async def test_admin_deletion_retry_expedites_job_and_audits_reason():
    from datetime import UTC, datetime, timedelta
    from types import SimpleNamespace

    from api.api.v1.admin_account_lifecycle import (
        AdminDeletionRetryRequest,
        retry_account_deletion_job,
    )

    admin_id = uuid.uuid4()
    user_id = uuid.uuid4()
    event_id = uuid.uuid4()
    event = SimpleNamespace(
        id=event_id,
        event_type="account.deletion.execute",
        payload={"user_id": str(user_id)},
        status="pending",
        attempts=6,
        processing_stage="retry_wait",
        last_error_category="RuntimeError",
        next_attempt_at=datetime.now(UTC) + timedelta(minutes=10),
    )
    db = MagicMock()
    db.scalar = AsyncMock(side_effect=[SimpleNamespace(id=uuid.uuid4()), event])
    db.add = MagicMock()
    db.commit = AsyncMock()
    principal = AuthenticatedPrincipal(
        user_id=admin_id,
        email="admin@example.test",
        roles=("admin",),
        status="active",
    )

    with patch(
        "api.api.v1.admin_account_lifecycle.set_rls_service_context",
        new_callable=AsyncMock,
    ) as set_context:
        result = await retry_account_deletion_job(
            event_id,
            AdminDeletionRetryRequest(
                reason="Provider outage verified; retry after investigation."
            ),
            principal=principal,
            db=db,
        )

    assert result["status"] == "pending"
    assert event.status == "pending"
    assert event.processing_stage == "admin_retry_requested"
    assert event.next_attempt_at <= datetime.now(UTC)
    assert event.attempts == 6
    assert event.last_error_category == "RuntimeError"
    set_context.assert_awaited_once_with(db, "account_deletion_admin")
    audit = next(item for item in db.add.call_args.args if isinstance(item, AuditLog))
    assert audit.actor_id == admin_id
    assert audit.subject_id == user_id
    assert audit.action == "admin.account_deletion.retry_requested"
    assert audit.metadata_["reason"] == (
        "Provider outage verified; retry after investigation."
    )
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_admin_deletion_retry_rejects_completed_jobs():
    from types import SimpleNamespace

    from api.api.v1.admin_account_lifecycle import (
        AdminDeletionRetryRequest,
        retry_account_deletion_job,
    )

    event_id = uuid.uuid4()
    db = MagicMock()
    db.execute = AsyncMock()
    db.scalar = AsyncMock(
        side_effect=[
            SimpleNamespace(id=uuid.uuid4()),
            SimpleNamespace(
                id=event_id,
                event_type="account.deletion.execute",
                payload={"user_id": str(uuid.uuid4())},
                status="processed",
                attempts=3,
                processing_stage="completed",
                last_error_category=None,
            ),
        ]
    )
    db.commit = AsyncMock()
    principal = AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email="admin@example.test",
        roles=("admin",),
        status="active",
    )

    with pytest.raises(ConflictError, match="already completed"):
        await retry_account_deletion_job(
            event_id,
            AdminDeletionRetryRequest(reason="Reviewed deletion completion."),
            principal=principal,
            db=db,
        )
    db.commit.assert_not_awaited()
