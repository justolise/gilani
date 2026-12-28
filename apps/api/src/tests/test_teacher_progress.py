from __future__ import annotations

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.dialects import postgresql

from api.auth.provisioning import AuthenticatedPrincipal
from api.core.errors import ForbiddenError, NotFoundError
from api.schemas.teacher_progress import TeacherLearnerProgressResponse
from api.services.teacher_progress_service import TeacherProgressService


def _principal(role: str) -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email=f"{role}@example.test",
        roles=(role,),
        status="active",
    )


def _result(value):
    result = MagicMock()
    result.scalar_one_or_none.return_value = value
    return result


@pytest.mark.asyncio
async def test_teacher_progress_returns_only_aggregate_metrics():
    teacher = _principal("teacher")
    student_id = uuid.uuid4()
    summary = {
        "student_id": str(student_id),
        "quiz_attempts": 4,
        "quiz_average_accuracy_percent": 82.5,
        "study_tasks_completed": 6,
        "study_tasks_total": 8,
        "study_tasks_completion_percent": 75.0,
        "upcoming_study_tasks": 2,
        "last_activity_at": datetime.now(UTC).isoformat(),
    }
    db = MagicMock()
    db.execute = AsyncMock(return_value=_result(summary))

    response = await TeacherProgressService(db).get_student_progress(teacher, student_id)

    assert isinstance(response, TeacherLearnerProgressResponse)
    assert response.student_id == student_id
    assert response.quiz_attempts == 4
    assert response.quiz_average_accuracy_percent == 82.5
    assert response.study_tasks_completed == 6
    assert response.study_tasks_total == 8
    assert response.study_tasks_completion_percent == 75.0
    assert response.upcoming_study_tasks == 2
    assert not hasattr(response, "answers")
    assert not hasattr(response, "topics")

    statement = db.execute.await_args.args[0]
    sql = str(
        statement.compile(
            dialect=postgresql.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )
    assert "identity.teacher_student_progress_summary" in sql
    assert str(student_id) in sql


@pytest.mark.asyncio
async def test_teacher_progress_hides_learners_without_active_assignment():
    teacher = _principal("teacher")
    db = MagicMock()
    db.execute = AsyncMock(return_value=_result(None))

    with pytest.raises(NotFoundError, match="active teacher relationship"):
        await TeacherProgressService(db).get_student_progress(teacher, uuid.uuid4())


@pytest.mark.asyncio
async def test_non_teacher_cannot_request_teacher_progress():
    student = _principal("student")
    db = MagicMock()
    db.execute = AsyncMock()

    with pytest.raises(ForbiddenError, match="teacher account"):
        await TeacherProgressService(db).get_student_progress(student, uuid.uuid4())

    db.execute.assert_not_awaited()
