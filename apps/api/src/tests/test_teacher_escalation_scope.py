from __future__ import annotations

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.dialects import postgresql

from api.auth.provisioning import AuthenticatedPrincipal
from api.core.errors import BadRequestError, ForbiddenError, NotFoundError
from api.db.repositories.learning_repository import LearningRepository
from api.schemas.learning import EscalationRequest
from api.services.learning_service import LearningService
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


def _scope_result(*, value=None, values=None):
    result = MagicMock()
    result.scalar_one.return_value = value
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


@pytest.mark.asyncio
async def test_independent_teacher_cannot_access_student_without_active_assignment():
    teacher_id = uuid.uuid4()
    student_id = uuid.uuid4()
    session = AsyncMock()
    session.execute = AsyncMock(return_value=_scope_result(value=False))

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
    roster_page = MagicMock()
    roster_page.mappings.return_value.all.return_value = [
        {"student_id": student_id, "total_count": 1}
    ]
    session.execute = AsyncMock(
        side_effect=[
            _scope_result(value=teacher_user),
            _scope_result(values=["teacher"]),
            _scope_result(value=teacher_profile),
            roster_page,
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


@pytest.mark.asyncio
async def test_student_cannot_create_escalation_for_teacher_outside_scope():
    student_id = uuid.uuid4()
    teacher_id = uuid.uuid4()
    thread_id = uuid.uuid4()
    principal = AuthenticatedPrincipal(
        user_id=student_id,
        email="student@example.test",
        roles=("student",),
        status="active",
    )
    session = AsyncMock()
    service = LearningService(session)

    with (
        patch.object(
            service._repo,
            "get_thread",
            new_callable=AsyncMock,
            return_value=SimpleNamespace(id=thread_id),
        ),
        patch.object(
            service._repo,
            "get_open_escalation",
            new_callable=AsyncMock,
            return_value=None,
        ),
        patch(
            "api.services.learning_service.ensure_teacher_student_scope",
            new_callable=AsyncMock,
            side_effect=NotFoundError("No active teacher relationship."),
        ) as check_scope,
        patch.object(service._repo, "create_escalation", new_callable=AsyncMock) as create,
    ):
        with pytest.raises(NotFoundError, match="No active teacher relationship"):
            await service.create_escalation(
                principal,
                thread_id,
                EscalationRequest(
                    reason="Please review this study session.",
                    reviewer_id=teacher_id,
                ),
            )

    check_scope.assert_awaited_once_with(
        session,
        teacher_id=teacher_id,
        student_id=student_id,
    )
    create.assert_not_awaited()


@pytest.mark.asyncio
async def test_teacher_cannot_create_student_escalation():
    teacher_id = uuid.uuid4()
    thread_id = uuid.uuid4()
    principal = AuthenticatedPrincipal(
        user_id=teacher_id,
        email="teacher@example.test",
        roles=("teacher",),
        status="active",
    )
    session = AsyncMock()
    service = LearningService(session)

    with (
        patch.object(service._repo, "get_thread", new_callable=AsyncMock) as get_thread,
        patch.object(service._repo, "create_escalation", new_callable=AsyncMock) as create,
    ):
        with pytest.raises(ForbiddenError, match="Only student accounts"):
            await service.create_escalation(
                principal,
                thread_id,
                EscalationRequest(reason="Please review this session."),
            )

    get_thread.assert_not_awaited()
    create.assert_not_awaited()


def test_escalation_cannot_be_resolved_before_review_starts():
    from api.api.v1.teacher_escalations import _validate_escalation_transition

    with pytest.raises(BadRequestError, match="before resolving"):
        _validate_escalation_transition("open", "resolved")

    with pytest.raises(BadRequestError, match="before resolving"):
        _validate_escalation_transition("open", "closed")

    _validate_escalation_transition("open", "in_review")
    _validate_escalation_transition("in_review", "resolved")
    _validate_escalation_transition("in_review", "closed")


def test_resolving_escalation_requires_a_nonempty_guidance_note():
    from api.api.v1.teacher_escalations import _validate_resolution_note

    with pytest.raises(BadRequestError, match="resolution note is required"):
        _validate_resolution_note("resolved", None)

    with pytest.raises(BadRequestError, match="resolution note is required"):
        _validate_resolution_note("resolved", "   ")

    _validate_resolution_note("resolved", "Reviewed and corrected the reasoning.")
    _validate_resolution_note("closed", None)


@pytest.mark.asyncio
async def test_teacher_student_scope_accepts_database_authorization():
    teacher_id = uuid.uuid4()
    student_id = uuid.uuid4()
    session = AsyncMock()
    session.execute = AsyncMock(return_value=_scope_result(value=True))

    await ensure_teacher_student_scope(session, teacher_id, student_id)

    session.execute.assert_awaited_once()
