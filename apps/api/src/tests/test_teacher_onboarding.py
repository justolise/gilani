from __future__ import annotations

import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Literal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from api.auth.guards import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db
from api.core.errors import BadRequestError
from api.db.models.communications import Notification
from api.db.models.identity import (
    School,
    SchoolMembership,
    TeacherApplication,
    TeacherProfile,
    TeacherStudentAssignment,
    UserRole,
    UserRoleHistory,
)
from api.main import app
from api.schemas.admin_teachers import (
    AdminSchoolReviewRequest,
    AdminTeacherApplicationReviewRequest,
)
from api.schemas.teacher import (
    TeacherApplicationCreateRequest,
    TeacherApplicationResponse,
    TeacherApplicationUpdateRequest,
)
from api.services.teacher_admin_service import TeacherAdminService
from api.services.teacher_onboarding_service import TeacherOnboardingService


def _student(age_group: str = "18_plus") -> tuple[AuthenticatedPrincipal, SimpleNamespace]:
    user_id = uuid.uuid4()
    principal = AuthenticatedPrincipal(
        user_id=user_id,
        email="teacher.applicant@example.test",
        roles=("student",),
        status="active",
    )
    profile = SimpleNamespace(
        user_id=user_id,
        onboarding_completed=True,
        preferences={"age_group": age_group},
    )
    return principal, profile


def _result(value=None, *, rows=None):
    result = MagicMock()
    result.scalar_one_or_none.return_value = value
    if rows is not None:
        result.scalars.return_value.all.return_value = rows
    return result


def _independent_payload() -> TeacherApplicationCreateRequest:
    return TeacherApplicationCreateRequest(
        application_type="independent",
        subjects=["Mathematics", "Physics"],
        qualifications=["BEd Science"],
        years_experience=4,
        professional_bio=(
            "I teach secondary mathematics and physics with a focus on clear "
            "explanations, practical examples, and learner confidence."
        ),
    )


def test_independent_application_rejects_school_fields():
    with pytest.raises(ValueError):
        TeacherApplicationCreateRequest(
            application_type="independent",
            school_name="Example School",
            subjects=["Mathematics"],
            qualifications=["BEd"],
            professional_bio="Experienced teacher with a strong learner-centred approach.",
        )


def test_school_application_requires_school_details():
    with pytest.raises(ValueError):
        TeacherApplicationCreateRequest(
            application_type="school",
            subjects=["Mathematics"],
            qualifications=["BEd"],
            professional_bio="Experienced teacher with a strong learner-centred approach.",
        )


def test_school_registration_requires_contact_email():
    with pytest.raises(ValueError):
        TeacherApplicationCreateRequest(
            application_type="school",
            school_name="Example School",
            subjects=["Mathematics"],
            qualifications=["BEd"],
            professional_bio="Experienced teacher with a strong learner-centred approach.",
        )


@pytest.mark.asyncio
async def test_minor_cannot_submit_teacher_application():
    principal, profile = _student("under_18")
    db = MagicMock()
    db.execute = AsyncMock(return_value=_result(profile))
    db.add = MagicMock()
    db.commit = AsyncMock()

    with pytest.raises(BadRequestError, match="18 or older"):
        await TeacherOnboardingService(db).submit_application(principal, _independent_payload())

    db.add.assert_not_called()
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_independent_application_does_not_grant_teacher_role():
    principal, profile = _student()
    db = MagicMock()
    db.execute = AsyncMock(side_effect=[_result(profile), _result(None)])
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.rollback = AsyncMock()

    response = await TeacherOnboardingService(db).submit_application(
        principal, _independent_payload()
    )

    added = [call.args[0] for call in db.add.call_args_list]
    application = next(item for item in added if isinstance(item, TeacherApplication))
    assert response.status == "pending"
    assert application.application_type == "independent"
    assert application.school_id is None
    assert not any(isinstance(item, UserRoleHistory) for item in added)
    assert not any(type(item).__name__ == "UserRole" for item in added)
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_verified_teacher_can_apply_to_change_school_affiliation():
    student, profile = _student()
    principal = AuthenticatedPrincipal(
        user_id=student.user_id,
        email=student.email,
        roles=("student", "teacher"),
        status="active",
    )
    payload = TeacherApplicationCreateRequest(
        application_type="school",
        school_name="Nairobi Learning Academy",
        school_contact_email="admin@nairobi-learning.example",
        subjects=["Mathematics"],
        qualifications=["BEd Mathematics"],
        years_experience=5,
        professional_bio=(
            "I teach secondary mathematics using clear explanations, guided practice, "
            "and structured exam preparation."
        ),
    )
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            _result("verified"),
            _result(profile),
            _result(None),
            _result(None),
            _result(None),
        ]
    )
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.rollback = AsyncMock()

    response = await TeacherOnboardingService(db).submit_application(principal, payload)

    added = [call.args[0] for call in db.add.call_args_list]
    application = next(item for item in added if isinstance(item, TeacherApplication))
    assert response.status == "pending"
    assert application.application_type == "school"
    assert application.school_name == "Nairobi Learning Academy"
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_applicant_must_select_an_existing_verified_school():
    principal, profile = _student()
    verified_school = School(
        id=uuid.uuid4(),
        name="Nairobi Learning Academy",
        slug="nairobi-learning-academy",
        country="KE",
        status="verified",
        created_by=uuid.uuid4(),
    )
    payload = TeacherApplicationCreateRequest(
        application_type="school",
        school_name="Nairobi Learning Academy",
        school_contact_email="applicant@nairobi-learning.example",
        subjects=["Mathematics"],
        qualifications=["BEd Mathematics"],
        years_experience=4,
        professional_bio="I teach secondary mathematics with a learner-centred approach.",
    )
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            _result(profile),
            _result(None),
            _result(verified_school),
        ]
    )
    db.add = MagicMock()
    db.commit = AsyncMock()

    with pytest.raises(BadRequestError, match="Select it from the verified school list"):
        await TeacherOnboardingService(db).submit_application(principal, payload)

    db.add.assert_not_called()
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_school_application_registers_pending_school_and_membership():
    principal, profile = _student()
    payload = TeacherApplicationCreateRequest(
        application_type="school",
        school_name="Nairobi Learning Academy",
        school_contact_email="admin@nairobi-learning.example",
        school_website="https://nairobi-learning.example",
        subjects=["Chemistry"],
        qualifications=["BSc Chemistry", "PGDE"],
        years_experience=6,
        professional_bio=(
            "I teach secondary chemistry using demonstrations, guided practice, "
            "and structured exam preparation."
        ),
    )
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            _result(profile),
            _result(None),
            _result(None),
            _result(None),
        ]
    )
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.rollback = AsyncMock()

    response = await TeacherOnboardingService(db).submit_application(principal, payload)

    added = [call.args[0] for call in db.add.call_args_list]
    school = next(item for item in added if isinstance(item, School))
    membership = next(item for item in added if isinstance(item, SchoolMembership))
    application = next(item for item in added if isinstance(item, TeacherApplication))
    assert response.application_type == "school"
    assert response.school_name == "Nairobi Learning Academy"
    assert response.school_status == "pending"
    assert school.status == "pending"
    assert membership.status == "pending"
    assert membership.member_role == "teacher"
    assert application.school_id == school.id
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_admin_approval_promotes_student_and_preserves_admin_role():
    admin = AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email="admin@example.test",
        roles=("admin",),
        status="active",
    )
    applicant_id = uuid.uuid4()
    school_id = uuid.uuid4()
    application = TeacherApplication(
        id=uuid.uuid4(),
        user_id=applicant_id,
        application_type="school",
        school_id=school_id,
        school_name="Verified School",
        subjects=["Mathematics"],
        qualifications=["BEd Mathematics"],
        years_experience=5,
        professional_bio="A qualified teacher with experience teaching secondary mathematics.",
        status="pending",
        submitted_at=datetime.now(UTC),
    )
    school = School(
        id=school_id,
        name="Verified School",
        slug="verified-school",
        country="KE",
        status="verified",
        created_by=admin.user_id,
    )
    membership = SchoolMembership(
        id=uuid.uuid4(),
        school_id=school_id,
        user_id=applicant_id,
        member_role="teacher",
        status="pending",
    )
    student_role = UserRole(
        id=uuid.uuid4(),
        user_id=applicant_id,
        role_key="student",
        revoked_at=None,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    admin_role = UserRole(
        id=uuid.uuid4(),
        user_id=applicant_id,
        role_key="admin",
        revoked_at=None,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    old_assignment = TeacherStudentAssignment(
        id=uuid.uuid4(),
        teacher_id=applicant_id,
        student_id=uuid.uuid4(),
        school_id=None,
        requested_by=applicant_id,
        status="active",
    )
    final_row = (
        application,
        "teacher@example.test",
        "New Teacher",
        school.name,
        school.status,
    )
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            MagicMock(),
            _result(application),
            _result(school),
            _result(None),
            _result(rows=[]),
            _result(rows=[old_assignment]),
            _result(membership),
            _result(rows=[student_role, admin_role]),
            MagicMock(),
            MagicMock(),
            MagicMock(one=MagicMock(return_value=final_row)),
        ]
    )
    db.add = MagicMock()
    db.commit = AsyncMock()

    with patch("api.services.teacher_admin_service.invalidate_principal_cache"):
        response = await TeacherAdminService(db).review_application(
            admin,
            application.id,
            AdminTeacherApplicationReviewRequest(status="approved"),
        )

    added = [call.args[0] for call in db.add.call_args_list]
    teacher_profile = next(item for item in added if isinstance(item, TeacherProfile))
    history = next(item for item in added if isinstance(item, UserRoleHistory))
    assert response.status == "approved"
    assert application.status == "approved"
    assert membership.status == "active"
    assert old_assignment.status == "revoked"
    assert old_assignment.ended_at is not None
    assignment_notifications = [item for item in added if isinstance(item, Notification)]
    assert len(assignment_notifications) == 1
    assert assignment_notifications[0].user_id == old_assignment.student_id
    assert teacher_profile.verification_status == "verified"
    assert history.previous_role == "admin,student"
    assert history.new_role == "admin,teacher"
    assert student_role.revoked_at is not None
    assert admin_role.revoked_at is None
    assert db.execute.await_count == 11
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_admin_cannot_approve_school_teacher_before_school_verification():
    admin = AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email="admin@example.test",
        roles=("admin",),
        status="active",
    )
    applicant_id = uuid.uuid4()
    school = School(
        id=uuid.uuid4(),
        name="Pending School",
        slug="pending-school",
        country="KE",
        status="pending",
        created_by=applicant_id,
    )
    application = TeacherApplication(
        id=uuid.uuid4(),
        user_id=applicant_id,
        application_type="school",
        school_id=school.id,
        school_name=school.name,
        subjects=["Mathematics"],
        qualifications=["BEd Mathematics"],
        years_experience=3,
        professional_bio="A qualified teacher with experience teaching secondary mathematics.",
        status="pending",
        submitted_at=datetime.now(UTC),
    )
    db = MagicMock()
    db.execute = AsyncMock(side_effect=[MagicMock(), _result(application), _result(school)])
    db.commit = AsyncMock()

    with pytest.raises(BadRequestError, match="Verify the school"):
        await TeacherAdminService(db).review_application(
            admin,
            application.id,
            AdminTeacherApplicationReviewRequest(status="approved"),
        )

    assert application.status == "pending"
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_non_admin_cannot_review_teacher_applications():
    principal, _ = _student()
    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_current_principal] = lambda: principal
    app.dependency_overrides[get_db] = lambda: MagicMock()

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.patch(
                f"/v1/admin/teachers/applications/{uuid.uuid4()}",
                json={"status": "rejected", "review_note": "Not authorized."},
            )
        assert response.status_code == 403
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


@pytest.mark.asyncio
async def test_teacher_application_route_is_registered_and_authenticated():
    principal, _ = _student()
    now = datetime.now(UTC)
    response_model = TeacherApplicationResponse(
        id=uuid.uuid4(),
        application_type="independent",
        subjects=["Mathematics"],
        qualifications=["BEd Mathematics"],
        years_experience=5,
        professional_bio="A qualified teacher with experience teaching secondary mathematics.",
        status="pending",
        submitted_at=now,
    )
    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_current_principal] = lambda: principal
    app.dependency_overrides[get_db] = lambda: MagicMock()

    with patch(
        "api.api.v1.teacher_onboarding.TeacherOnboardingService.submit_application",
        new_callable=AsyncMock,
        return_value=response_model,
    ) as submit:
        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.post(
                    "/v1/teacher/applications",
                    json={
                        "application_type": "independent",
                        "subjects": ["Mathematics"],
                        "qualifications": ["BEd Mathematics"],
                        "years_experience": 5,
                        "professional_bio": (
                            "A qualified teacher with experience teaching secondary mathematics."
                        ),
                    },
                )
            assert response.status_code == 201
            assert response.json()["status"] == "pending"
            submit.assert_awaited_once()
        finally:
            app.dependency_overrides.clear()
            app.dependency_overrides.update(previous)


@pytest.mark.asyncio
async def test_applicant_can_withdraw_and_revoke_pending_school_membership():
    principal, _ = _student()
    school_id = uuid.uuid4()
    application = TeacherApplication(
        id=uuid.uuid4(),
        user_id=principal.user_id,
        application_type="school",
        school_id=school_id,
        school_name="Example School",
        subjects=["Mathematics"],
        qualifications=["BEd"],
        years_experience=2,
        professional_bio="An experienced mathematics teacher focused on learner growth.",
        status="pending",
        submitted_at=datetime.now(UTC),
    )
    membership = SchoolMembership(
        id=uuid.uuid4(),
        school_id=school_id,
        user_id=principal.user_id,
        member_role="teacher",
        status="pending",
    )
    db = MagicMock()
    db.execute = AsyncMock(side_effect=[_result(application), _result(membership)])
    db.add = MagicMock()
    db.commit = AsyncMock()

    response = await TeacherOnboardingService(db).withdraw_application(principal, application.id)

    assert response.status == "withdrawn"
    assert application.status == "withdrawn"
    assert membership.status == "revoked"
    assert membership.reviewed_at is None
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_applicant_can_answer_information_request():
    principal, _ = _student()
    application = TeacherApplication(
        id=uuid.uuid4(),
        user_id=principal.user_id,
        application_type="independent",
        subjects=["Mathematics"],
        qualifications=["BEd"],
        years_experience=2,
        professional_bio="An experienced mathematics teacher focused on learner growth.",
        status="needs_information",
        submitted_at=datetime.now(UTC),
        reviewed_by=uuid.uuid4(),
        reviewed_at=datetime.now(UTC),
        review_note="Please provide more detail about your experience.",
    )
    db = MagicMock()
    db.execute = AsyncMock(return_value=_result(application))
    db.add = MagicMock()
    db.commit = AsyncMock()

    response = await TeacherOnboardingService(db).update_application(
        principal,
        application.id,
        TeacherApplicationUpdateRequest(
            subjects=["Mathematics", "Physics"],
            qualifications=["BEd Science"],
            years_experience=4,
            professional_bio=(
                "I teach secondary mathematics and physics with a focus on clear "
                "explanations, practical examples, and learner confidence."
            ),
        ),
    )

    assert response.status == "pending"
    assert application.status == "pending"
    assert application.review_note is None
    assert application.reviewed_by is None
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_school_suspension_revokes_teacher_access_and_assignments():
    admin = AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email="admin@example.test",
        roles=("admin",),
        status="active",
    )
    school = School(
        id=uuid.uuid4(),
        name="Example School",
        slug="example-school",
        country="KE",
        status="verified",
        created_by=admin.user_id,
    )
    teacher_profile = TeacherProfile(
        user_id=uuid.uuid4(),
        application_type="school",
        school_id=school.id,
        subjects=["Mathematics"],
        qualifications=["BEd"],
        years_experience=3,
        professional_bio="A verified teacher with experience in secondary mathematics.",
        verification_status="verified",
        approved_at=datetime.now(UTC),
    )
    approved_application = TeacherApplication(
        id=uuid.uuid4(),
        user_id=teacher_profile.user_id,
        application_type="school",
        school_id=school.id,
        school_name=school.name,
        subjects=["Mathematics"],
        qualifications=["BEd"],
        years_experience=3,
        professional_bio=teacher_profile.professional_bio,
        status="approved",
        submitted_at=datetime.now(UTC),
    )
    membership = SchoolMembership(
        id=uuid.uuid4(),
        school_id=school.id,
        user_id=teacher_profile.user_id,
        member_role="teacher",
        status="active",
    )
    student_id = uuid.uuid4()
    student_membership = SchoolMembership(
        id=uuid.uuid4(),
        school_id=school.id,
        user_id=student_id,
        member_role="student",
        status="active",
    )
    assignment = TeacherStudentAssignment(
        id=uuid.uuid4(),
        teacher_id=teacher_profile.user_id,
        student_id=student_id,
        school_id=school.id,
        requested_by=teacher_profile.user_id,
        status="active",
    )
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            _result(school),
            _result(rows=[teacher_profile]),
            _result(rows=[approved_application]),
            _result(rows=[membership, student_membership]),
            _result(rows=[assignment]),
        ]
    )
    db.add = MagicMock()
    db.commit = AsyncMock()

    response = await TeacherAdminService(db).review_school(
        admin,
        school.id,
        AdminSchoolReviewRequest(
            status="suspended",
            review_note="The school registration requires further verification.",
        ),
    )

    assert response.status == "suspended"
    assert teacher_profile.verification_status == "suspended"
    assert approved_application.status == "rejected"
    assert membership.status == "revoked"
    assert student_membership.status == "revoked"
    assert assignment.status == "revoked"
    assert assignment.ended_at is not None
    notifications = [
        call.args[0] for call in db.add.call_args_list if isinstance(call.args[0], Notification)
    ]
    assert any(item.user_id == assignment.student_id for item in notifications)
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["rejected", "needs_information"])
async def test_admin_teacher_application_review_requires_a_note(
    status: Literal["rejected", "needs_information"],
):
    service = TeacherAdminService(AsyncMock())
    principal = AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email="admin@example.test",
        roles=("admin",),
        status="active",
    )

    with pytest.raises(BadRequestError, match="review note is required"):
        await service.review_application(
            principal,
            uuid.uuid4(),
            AdminTeacherApplicationReviewRequest(status=status, review_note="   "),
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["rejected", "suspended"])
async def test_admin_school_review_requires_a_note(
    status: Literal["rejected", "suspended"],
):
    service = TeacherAdminService(AsyncMock())
    principal = AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email="admin@example.test",
        roles=("admin",),
        status="active",
    )

    with pytest.raises(BadRequestError, match="review note is required"):
        await service.review_school(
            principal,
            uuid.uuid4(),
            AdminSchoolReviewRequest(status=status, review_note="   "),
        )
