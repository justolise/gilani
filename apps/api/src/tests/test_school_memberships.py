from __future__ import annotations

import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from api.auth.provisioning import AuthenticatedPrincipal
from api.core.errors import BadRequestError, ConflictError, ForbiddenError
from api.db.models.audit import AuditLog
from api.db.models.communications import Notification
from api.db.models.identity import SchoolMembership
from api.schemas.school_memberships import (
    AdminSchoolMembershipReviewRequest,
    StudentSchoolMembershipRequest,
)
from api.services.school_membership_service import SchoolMembershipService


def _principal(role: str) -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email=f"{role}@example.test",
        roles=(role,),
        status="active",
    )


def _result(value=None, *, rows=None, row=None):
    result = MagicMock()
    result.scalar_one_or_none.return_value = value
    result.scalar_one.return_value = value
    result.scalars.return_value.all.return_value = rows or []
    result.all.return_value = rows or []
    result.one_or_none.return_value = row
    return result


@pytest.mark.asyncio
async def test_student_can_request_membership_in_verified_school():
    student = _principal("student")
    school = SimpleNamespace(
        id=uuid.uuid4(),
        name="Nairobi Learning Academy",
        country="KE",
        status="verified",
    )
    db = MagicMock()
    db.execute = AsyncMock(side_effect=[_result(school), _result(None)])
    db.add = MagicMock()
    db.commit = AsyncMock()

    response = await SchoolMembershipService(db).request_student_membership(
        student,
        StudentSchoolMembershipRequest(school_id=school.id),
    )

    membership = next(
        item
        for item in (call.args[0] for call in db.add.call_args_list)
        if isinstance(item, SchoolMembership)
    )
    audit = next(
        item
        for item in (call.args[0] for call in db.add.call_args_list)
        if isinstance(item, AuditLog)
    )
    assert response.status == "pending"
    assert membership.user_id == student.user_id
    assert membership.member_role == "student"
    assert audit.action == "student.school_membership.requested"
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_student_cannot_request_school_membership_when_not_a_student():
    teacher = _principal("teacher")
    db = MagicMock()
    db.execute = AsyncMock()
    db.add = MagicMock()

    with pytest.raises(ForbiddenError, match="Only student accounts"):
        await SchoolMembershipService(db).request_student_membership(
            teacher,
            StudentSchoolMembershipRequest(school_id=uuid.uuid4()),
        )

    db.execute.assert_not_awaited()
    db.add.assert_not_called()


@pytest.mark.asyncio
async def test_student_cannot_create_duplicate_pending_membership():
    student = _principal("student")
    school = SimpleNamespace(
        id=uuid.uuid4(),
        name="Nairobi Learning Academy",
        country="KE",
        status="verified",
    )
    existing = SimpleNamespace(status="pending")
    db = MagicMock()
    db.execute = AsyncMock(side_effect=[_result(school), _result(existing)])
    db.add = MagicMock()

    with pytest.raises(ConflictError, match="already have a pending or active"):
        await SchoolMembershipService(db).request_student_membership(
            student,
            StudentSchoolMembershipRequest(school_id=school.id),
        )

    db.add.assert_not_called()


@pytest.mark.asyncio
async def test_admin_approval_activates_membership_and_notifies_student():
    admin = _principal("admin")
    student_id = uuid.uuid4()
    school = SimpleNamespace(
        id=uuid.uuid4(),
        name="Nairobi Learning Academy",
        status="verified",
    )
    membership = SimpleNamespace(
        id=uuid.uuid4(),
        school_id=school.id,
        user_id=student_id,
        member_role="student",
        status="pending",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
        reviewed_at=None,
        review_note=None,
    )
    student = SimpleNamespace(id=student_id, email="learner@example.test", status="active")
    profile = SimpleNamespace(display_name="Learner One", grade_level="Form 2", curriculum="KCSE")
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            MagicMock(),
            _result(admin.user_id),
            _result(membership),
            _result(school),
            _result(row=(student, profile)),
            _result("student"),
        ]
    )
    db.add = MagicMock()
    db.commit = AsyncMock()

    response = await SchoolMembershipService(db).review_student_membership(
        admin,
        membership.id,
        AdminSchoolMembershipReviewRequest(status="active"),
    )

    added = [call.args[0] for call in db.add.call_args_list]
    notification = next(item for item in added if isinstance(item, Notification))
    audit = next(item for item in added if isinstance(item, AuditLog))
    assert response.status == "active"
    assert membership.reviewed_by == admin.user_id
    assert notification.user_id == student_id
    assert "approved" in notification.body
    assert audit.action == "admin.student_school_membership.reviewed"
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_rejection_requires_an_administrator_note():
    admin = _principal("admin")
    membership = SimpleNamespace(
        id=uuid.uuid4(),
        school_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        member_role="student",
        status="pending",
    )
    db = MagicMock()
    db.execute = AsyncMock(return_value=_result(membership))
    db.commit = AsyncMock()

    with pytest.raises(BadRequestError, match="review note is required"):
        await SchoolMembershipService(db).review_student_membership(
            admin,
            membership.id,
            AdminSchoolMembershipReviewRequest(status="rejected"),
        )

    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_independent_teacher_cannot_read_school_roster():
    teacher = _principal("teacher")
    teacher_profile = SimpleNamespace(
        application_type="independent",
        school_id=None,
        verification_status="verified",
    )
    db = MagicMock()
    db.execute = AsyncMock(side_effect=[_result(True), _result(teacher_profile)])

    with pytest.raises(ForbiddenError, match="verified school affiliation"):
        await SchoolMembershipService(db).list_teacher_school_roster(teacher)

    assert db.execute.await_count == 2


@pytest.mark.asyncio
async def test_teacher_roster_keeps_total_when_requested_page_is_out_of_range():
    teacher = _principal("teacher")
    school_id = uuid.uuid4()
    teacher_profile = SimpleNamespace(
        application_type="school",
        school_id=school_id,
        verification_status="verified",
    )
    school = SimpleNamespace(id=school_id, name="Nairobi Learning Academy", status="verified")

    empty_page = MagicMock()
    empty_page.mappings.return_value.all.return_value = []
    first_page_probe = MagicMock()
    first_page_probe.mappings.return_value.all.return_value = [
        {
            "student_id": uuid.uuid4(),
            "display_name": "Learner",
            "grade_level": "Form 2",
            "curriculum": "KCSE",
            "total_count": 37,
        }
    ]

    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            _result(True),
            _result(teacher_profile),
            _result(school),
            empty_page,
            first_page_probe,
        ]
    )

    response = await SchoolMembershipService(db).list_teacher_school_roster(
        teacher,
        limit=20,
        offset=60,
    )

    assert response.students == []
    assert response.total == 37
    assert db.execute.await_count == 5
