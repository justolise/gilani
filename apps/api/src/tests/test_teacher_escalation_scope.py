from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.dialects import postgresql

from api.api.v1.teacher_escalations import _require_verified_teacher_or_admin
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.errors import ForbiddenError, NotFoundError
from api.db.repositories.learning_repository import LearningRepository
from api.services.teacher_scope import (
    ensure_teacher_student_scope,
    get_authorized_teacher_student_ids,
)


@pytest.mark.asyncio
async def test_teacher_escalation_list_excludes_unassigned_queue_items():
    teacher_id = uuid.uuid4()
    session = AsyncMock()
    result = MagicMock()
    result.scalars.return_value.all.return_value = []
    session.execute.return_value = result

    await LearningRepository(session).list_escalations_for_teacher(teacher_id)

    statement = session.execute.await_args.args[0]
    sql = str(
        statement.compile(
            dialect=postgresql.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )
    assert f"reviewer_id = '{teacher_id}'" in sql
    assert "reviewer_id IS NULL" not in sql


@pytest.mark.asyncio
async def test_admin_escalation_list_can_include_all_reviewers():
    admin_id = uuid.uuid4()
    session = AsyncMock()
    result = MagicMock()
    result.scalars.return_value.all.return_value = []
    session.execute.return_value = result

    await LearningRepository(session).list_escalations_for_teacher(
        admin_id,
        include_assigned_to_others=True,
    )

    statement = session.execute.await_args.args[0]
    sql = str(
        statement.compile(
            dialect=postgresql.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )
    assert "reviewer_id =" not in sql


@pytest.mark.asyncio
async def test_teacher_cannot_claim_an_unassigned_escalation():
    teacher_id = uuid.uuid4()
    escalation_id = uuid.uuid4()
    session = AsyncMock()
    result = MagicMock()
    result.scalar_one_or_none.return_value = None
    session.execute.return_value = result

    await LearningRepository(session).claim_escalation_for_review(
        escalation_id,
        reviewer_id=teacher_id,
        status="in_review",
    )

    statement = session.execute.await_args.args[0]
    sql = str(
        statement.compile(
            dialect=postgresql.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )
    assert f"reviewer_id = '{teacher_id}'" in sql
    assert "reviewer_id IS NULL" not in sql



@pytest.mark.asyncio
async def test_suspended_teacher_cannot_access_escalation_review_data():
    teacher = AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email="teacher@example.test",
        roles=("teacher",),
        status="active",
    )
    session = AsyncMock()
    result = MagicMock()
    result.scalar_one_or_none.return_value = "suspended"
    session.execute.return_value = result

    with pytest.raises(ForbiddenError, match="verified teacher profile"):
        await _require_verified_teacher_or_admin(teacher, session)

    session.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_admin_escalation_access_does_not_require_teacher_profile():
    admin = AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email="admin@example.test",
        roles=("admin",),
        status="active",
    )
    session = AsyncMock()

    await _require_verified_teacher_or_admin(admin, session)

    session.execute.assert_not_awaited()



def _scope_result(*, value=None, values=None):
    result = MagicMock()
    result.scalar_one_or_none.return_value = value
    result.scalars.return_value.all.return_value = values or []
    return result


@pytest.mark.asyncio
async def test_independent_teacher_scope_requires_active_assignment():
    teacher_id = uuid.uuid4()
    student_id = uuid.uuid4()
    teacher_user = SimpleNamespace(status="active", email_verified_at=object())
    teacher_profile = SimpleNamespace(application_type="independent", school_id=None)
    session = AsyncMock()
    session.execute = AsyncMock(
        side_effect=[
            _scope_result(value=teacher_user),
            _scope_result(values=["teacher"]),
            _scope_result(value=teacher_profile),
            _scope_result(values=[student_id]),
        ]
    )

    authorized = await get_authorized_teacher_student_ids(session, teacher_id)

    assert authorized == {student_id}
    await ensure_teacher_student_scope(session, teacher_id, student_id)


@pytest.mark.asyncio
async def test_independent_teacher_cannot_access_student_without_active_assignment():
    teacher_id = uuid.uuid4()
    student_id = uuid.uuid4()
    teacher_user = SimpleNamespace(status="active", email_verified_at=object())
    teacher_profile = SimpleNamespace(application_type="independent", school_id=None)
    session = AsyncMock()
    session.execute = AsyncMock(
        side_effect=[
            _scope_result(value=teacher_user),
            _scope_result(values=["teacher"]),
            _scope_result(value=teacher_profile),
            _scope_result(values=[]),
        ]
    )

    with pytest.raises(NotFoundError, match="No active, verified teacher"):
        await ensure_teacher_student_scope(session, teacher_id, student_id)


@pytest.mark.asyncio
async def test_school_teacher_scope_requires_verified_school_and_both_active_memberships():
    teacher_id = uuid.uuid4()
    student_id = uuid.uuid4()
    school_id = uuid.uuid4()
    teacher_user = SimpleNamespace(status="active", email_verified_at=object())
    teacher_profile = SimpleNamespace(application_type="school", school_id=school_id)
    session = AsyncMock()
    session.execute = AsyncMock(
        side_effect=[
            _scope_result(value=teacher_user),
            _scope_result(values=["teacher"]),
            _scope_result(value=teacher_profile),
            _scope_result(value=school_id),
            _scope_result(value=uuid.uuid4()),
            _scope_result(values=[student_id]),
        ]
    )

    authorized = await get_authorized_teacher_student_ids(session, teacher_id)

    assert authorized == {student_id}


@pytest.mark.asyncio
async def test_admin_can_review_without_teacher_assignment_scope():
    admin_id = uuid.uuid4()
    admin_user = SimpleNamespace(status="active", email_verified_at=object())
    session = AsyncMock()
    session.execute = AsyncMock(
        side_effect=[
            _scope_result(value=admin_user),
            _scope_result(values=["admin"]),
        ]
    )

    authorized = await get_authorized_teacher_student_ids(session, admin_id)

    assert authorized is None
