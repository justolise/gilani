from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.dialects import postgresql

from api.auth.provisioning import AuthenticatedPrincipal
from api.core.errors import ForbiddenError
from api.api.api.v1.teacher_escalations import _require_verified_teacher_or_admin
from api.db.repositories.learning_repository import LearningRepository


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
