from __future__ import annotations

import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Literal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.dialects import postgresql

from api.api.v1.admin import update_user_role
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.errors import ConflictError, ForbiddenError, NotFoundError
from api.db.models.audit import AuditLog
from api.db.models.communications import Notification
from api.db.models.identity import TeacherStudentAssignment
from api.schemas.admin import UpdateUserRoleRequest
from api.schemas.teacher_assignments import (
    TeacherAssignmentCreateRequest,
    TeacherAssignmentItemResponse,
    TeacherAssignmentRespondRequest,
)
from api.services.teacher_assignment_service import TeacherAssignmentService


def _principal(role: str) -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email=f"{role}@example.test",
        roles=(role,),
        status="active",
    )


def _result(value=None, *, scalar=None, rows=None):
    result = MagicMock()
    result.scalar_one_or_none.return_value = value
    result.scalar_one.return_value = scalar if scalar is not None else value
    result.all.return_value = rows or []
    result.scalars.return_value.all.return_value = rows or []
    return result


def test_assignment_request_accepts_student_id_for_school_roster():
    student_id = uuid.uuid4()

    request = TeacherAssignmentCreateRequest(student_id=student_id)

    assert request.student_id == student_id
    assert request.student_email is None


def test_assignment_request_requires_exactly_one_student_identifier():
    with pytest.raises(ValueError, match="exactly one"):
        TeacherAssignmentCreateRequest()

    with pytest.raises(ValueError, match="exactly one"):
        TeacherAssignmentCreateRequest(
            student_id=uuid.uuid4(),
            student_email="learner@example.test",
        )


def _teacher_profile(user_id: uuid.UUID, *, school_id=None, application_type="independent"):
    return SimpleNamespace(
        user_id=user_id,
        application_type=application_type,
        school_id=school_id,
        verification_status="verified",
        subjects=["Mathematics", "Physics"],
        professional_bio="A verified teacher supporting secondary learners.",
    )


def _assignment_response(
    teacher_id: uuid.UUID,
    student_id: uuid.UUID,
    status: Literal["pending", "active", "declined", "revoked"] = "pending",
) -> TeacherAssignmentItemResponse:
    now = datetime.now(UTC)
    return TeacherAssignmentItemResponse(
        id=uuid.uuid4(),
        teacher_id=teacher_id,
        student_id=student_id,
        requested_by=teacher_id,
        status=status,
        created_at=now,
        updated_at=now,
        teacher_subjects=["Mathematics"],
    )



@pytest.mark.asyncio
async def test_admin_role_removal_suspends_teacher_and_revokes_assignments():
    admin = _principal("admin")
    target_id = uuid.uuid4()
    user = SimpleNamespace(id=target_id)
    teacher_role = SimpleNamespace(role_key="teacher", revoked_at=None)
    teacher_profile = SimpleNamespace(verification_status="verified")
    assignment = SimpleNamespace(
        id=uuid.uuid4(),
        teacher_id=target_id,
        student_id=uuid.uuid4(),
        status="active",
        ended_at=None,
    )
    membership = SimpleNamespace(
        school_id=uuid.uuid4(),
        user_id=target_id,
        member_role="teacher",
        status="active",
        reviewed_by=None,
        reviewed_at=None,
    )
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            MagicMock(),
            _result(SimpleNamespace(id=admin.user_id)),
            _result(user),
            _result(rows=[teacher_role]),
            _result(teacher_profile),
            _result(rows=[assignment]),
            _result(rows=[membership]),
            MagicMock(),
            MagicMock(),
        ]
    )
    db.add = MagicMock()
    db.commit = AsyncMock()

    with patch("api.api.v1.admin.invalidate_principal_cache"):
        response = await update_user_role(
            target_id,
            UpdateUserRoleRequest(role="student", reason="Teacher access no longer required."),
            principal=admin,
            db=db,
        )

    assert response.previous_role == "teacher"
    assert response.new_role == "student"
    assert teacher_role.revoked_at is not None
    assert teacher_profile.verification_status == "suspended"
    assert assignment.status == "revoked"
    assert assignment.ended_at is not None
    assert membership.status == "revoked"
    added = [call.args[0] for call in db.add.call_args_list]
    notifications = [item for item in added if isinstance(item, Notification)]
    audit_entries = [item for item in added if isinstance(item, AuditLog)]
    assert any(item.user_id == assignment.student_id for item in notifications)
    assert any(item.action == "admin.teacher_access.revoked" for item in audit_entries)
    db.commit.assert_awaited_once()



@pytest.mark.asyncio
async def test_pending_teacher_request_does_not_expose_student_profile_details():
    teacher = _principal("teacher")
    assignment = SimpleNamespace(
        id=uuid.uuid4(),
        teacher_id=teacher.user_id,
        student_id=uuid.uuid4(),
        school_id=None,
        requested_by=teacher.user_id,
        status="pending",
        accepted_at=None,
        ended_at=None,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    count_result = MagicMock()
    count_result.scalar_one.return_value = 1
    rows_result = MagicMock()
    rows_result.all.return_value = [
        (
            assignment,
            None,
            None,
            None,
            None,
            ["Mathematics"],
            "A verified teacher supporting secondary learners.",
            None,
        )
    ]
    db = MagicMock()
    db.execute = AsyncMock(side_effect=[count_result, rows_result])

    response = await TeacherAssignmentService(db)._list_items(
        [TeacherStudentAssignment.teacher_id == teacher.user_id],
        limit=50,
        offset=0,
    )

    query = db.execute.await_args_list[1].args[0]
    sql = str(
        query.compile(
            dialect=postgresql.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )
    assert sql.count("CASE WHEN") == 3
    assert response.items[0].student_display_name is None
    assert response.items[0].student_grade_level is None
    assert response.items[0].student_curriculum is None
    assert response.items[0].teacher_subjects == ["Mathematics"]



@pytest.mark.asyncio
async def test_verified_independent_teacher_can_request_active_verified_student():
    teacher = _principal("teacher")
    student_id = uuid.uuid4()
    student = SimpleNamespace(
        id=student_id,
        email="learner@example.test",
        status="active",
        email_verified_at=datetime.now(UTC),
    )
    response = _assignment_response(teacher.user_id, student_id)
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            _result(scalar=True),
            _result(_teacher_profile(teacher.user_id)),
            _result(student),
            _result(uuid.uuid4()),
            _result(None),
            _result("Teacher Name"),
        ]
    )
    db.add = MagicMock()
    db.commit = AsyncMock()

    service = TeacherAssignmentService(db)
    with patch.object(service, "_get_item", new_callable=AsyncMock, return_value=response):
        result = await service.create_for_teacher(
            teacher,
            TeacherAssignmentCreateRequest(student_email="learner@example.test"),
        )

    added = [call.args[0] for call in db.add.call_args_list]
    assignment = next(item for item in added if isinstance(item, TeacherStudentAssignment))
    notification = next(item for item in added if isinstance(item, Notification))
    audit = next(item for item in added if isinstance(item, AuditLog))
    assert result.status == "pending"
    assert assignment.teacher_id == teacher.user_id
    assert assignment.student_id == student_id
    assert assignment.school_id is None
    assert assignment.requested_by == teacher.user_id
    assert notification.user_id == student_id
    assert notification.type == "teacher_assignment"
    assert audit.action == "teacher.assignment.requested"
    db.commit.assert_awaited_once()



@pytest.mark.asyncio
async def test_teacher_cannot_request_duplicate_pending_or_active_relationship():
    teacher = _principal("teacher")
    student = SimpleNamespace(
        id=uuid.uuid4(),
        email="learner@example.test",
        status="active",
        email_verified_at=datetime.now(UTC),
    )
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            _result(scalar=True),
            _result(_teacher_profile(teacher.user_id)),
            _result(student),
            _result(uuid.uuid4()),
            _result(uuid.uuid4()),
        ]
    )
    db.add = MagicMock()
    db.commit = AsyncMock()

    with pytest.raises(ConflictError, match="relationship already exists"):
        await TeacherAssignmentService(db).create_for_teacher(
            teacher,
            TeacherAssignmentCreateRequest(student_email="learner@example.test"),
        )

    db.add.assert_not_called()
    db.commit.assert_not_awaited()



@pytest.mark.asyncio
async def test_school_teacher_can_only_request_student_with_active_school_membership():
    teacher = _principal("teacher")
    school_id = uuid.uuid4()
    student = SimpleNamespace(
        id=uuid.uuid4(),
        email="learner@example.test",
        status="active",
        email_verified_at=datetime.now(UTC),
    )
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            _result(scalar=True),
            _result(
                _teacher_profile(
                    teacher.user_id,
                    school_id=school_id,
                    application_type="school",
                )
            ),
            _result(student),
            _result(uuid.uuid4()),
            _result(uuid.uuid4()),
            _result(scalar=True),
            _result(scalar=False),
        ]
    )
    db.add = MagicMock()
    db.commit = AsyncMock()

    with pytest.raises(ForbiddenError, match="active member of your verified school"):
        await TeacherAssignmentService(db).create_for_teacher(
            teacher,
            TeacherAssignmentCreateRequest(student_email="learner@example.test"),
        )

    db.add.assert_not_called()
    db.commit.assert_not_awaited()



@pytest.mark.asyncio
async def test_student_can_accept_own_pending_teacher_request():
    student = _principal("student")
    assignment = SimpleNamespace(
        id=uuid.uuid4(),
        student_id=student.user_id,
        teacher_id=uuid.uuid4(),
        status="pending",
        accepted_at=None,
        ended_at=None,
    )
    response = _assignment_response(assignment.teacher_id, student.user_id, "active")
    db = MagicMock()
    db.execute = AsyncMock(return_value=_result(assignment))
    db.add = MagicMock()
    db.commit = AsyncMock()

    service = TeacherAssignmentService(db)
    with patch.object(service, "_get_item", new_callable=AsyncMock, return_value=response):
        result = await service.respond_as_student(
            student,
            assignment.id,
            TeacherAssignmentRespondRequest(status="active"),
        )

    assert result.status == "active"
    assert assignment.status == "active"
    assert assignment.accepted_at is not None
    assert assignment.ended_at is None
    added = [call.args[0] for call in db.add.call_args_list]
    notifications = [item for item in added if isinstance(item, Notification)]
    audit_entries = [item for item in added if isinstance(item, AuditLog)]
    assert any(item.user_id == assignment.teacher_id for item in notifications)
    assert any(item.action == "student.teacher_assignment.accepted" for item in audit_entries)
    db.commit.assert_awaited_once()



@pytest.mark.asyncio
async def test_student_can_end_own_active_teacher_relationship():
    student = _principal("student")
    accepted_at = datetime.now(UTC)
    assignment = SimpleNamespace(
        id=uuid.uuid4(),
        student_id=student.user_id,
        teacher_id=uuid.uuid4(),
        status="active",
        accepted_at=accepted_at,
        ended_at=None,
    )
    response = _assignment_response(assignment.teacher_id, student.user_id, "revoked")
    db = MagicMock()
    db.execute = AsyncMock(return_value=_result(assignment))
    db.add = MagicMock()
    db.commit = AsyncMock()

    service = TeacherAssignmentService(db)
    with patch.object(service, "_get_item", new_callable=AsyncMock, return_value=response):
        result = await service.end_as_student(student, assignment.id)

    assert result.status == "revoked"
    assert assignment.status == "revoked"
    assert assignment.accepted_at == accepted_at
    assert assignment.ended_at is not None
    added = [call.args[0] for call in db.add.call_args_list]
    notifications = [item for item in added if isinstance(item, Notification)]
    audit_entries = [item for item in added if isinstance(item, AuditLog)]
    assert any(item.user_id == assignment.teacher_id for item in notifications)
    assert any(item.action == "student.teacher_assignment.revoked" for item in audit_entries)
    db.commit.assert_awaited_once()



@pytest.mark.asyncio
async def test_student_cannot_respond_to_another_students_request():
    student = _principal("student")
    db = MagicMock()
    db.execute = AsyncMock(return_value=_result(None))
    db.add = MagicMock()
    db.commit = AsyncMock()

    with pytest.raises(NotFoundError, match="Pending teacher relationship request"):
        await TeacherAssignmentService(db).respond_as_student(
            student,
            uuid.uuid4(),
            TeacherAssignmentRespondRequest(status="declined"),
        )

    db.add.assert_not_called()
    db.commit.assert_not_awaited()



@pytest.mark.asyncio
async def test_verified_teacher_can_revoke_own_pending_or_active_relationship():
    teacher = _principal("teacher")
    assignment = SimpleNamespace(
        id=uuid.uuid4(),
        teacher_id=teacher.user_id,
        student_id=uuid.uuid4(),
        status="active",
        accepted_at=datetime.now(UTC),
        ended_at=None,
    )
    response = _assignment_response(teacher.user_id, assignment.student_id, "revoked")
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            _result(scalar=True),
            _result(_teacher_profile(teacher.user_id)),
            _result(assignment),
        ]
    )
    db.add = MagicMock()
    db.commit = AsyncMock()

    service = TeacherAssignmentService(db)
    with patch.object(service, "_get_item", new_callable=AsyncMock, return_value=response):
        result = await service.revoke_for_teacher(teacher, assignment.id)

    assert result.status == "revoked"
    assert assignment.status == "revoked"
    assert assignment.ended_at is not None
    added = [call.args[0] for call in db.add.call_args_list]
    audit_entries = [item for item in added if isinstance(item, AuditLog)]
    assert any(item.action == "teacher.assignment.revoked" for item in audit_entries)
    db.commit.assert_awaited_once()




@pytest.mark.asyncio
async def test_teacher_assignment_requires_live_verified_teacher_authority():
    teacher = _principal("teacher")
    db = MagicMock()
    db.execute = AsyncMock(return_value=_result(scalar=False))

    with pytest.raises(ForbiddenError, match="verified, active teacher affiliation"):
        await TeacherAssignmentService(db)._get_verified_teacher(teacher)

    db.execute.assert_awaited_once()
