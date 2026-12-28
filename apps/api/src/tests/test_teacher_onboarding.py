from __future__ import annotations

import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from api.auth.guards import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db
from api.core.errors import BadRequestError
from api.db.models.audit import AuditLog
from api.db.models.identity import (
    School,
    SchoolMembership,
    TeacherApplication,
    TeacherProfile,
    UserRoleHistory,
)
from api.main import app
from api.schemas.admin_teachers import AdminTeacherApplicationReviewRequest
from api.schemas.teacher import TeacherApplicationCreateRequest, TeacherApplicationResponse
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

    with pytest.raises(BadRequestError, match="verified adult"):
        await TeacherOnboardingService(db).submit_application(
            principal, _independent_payload()
        )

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
async def test_admin_approval_adds_teacher_role_without_revoking_student_role():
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
            _result(application),
            _result(school),
            _result(None),
            _result(rows=[]),
            _result(membership),
            _result(rows=["student"]),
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
    assert teacher_profile.verification_status == "verified"
    assert history.previous_role == "student"
    assert history.new_role == "teacher"
    # The active student role is preserved; approval inserts/reactivates teacher only.
    assert db.execute.await_count == 9
    db.commit.assert_awaited_once()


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
