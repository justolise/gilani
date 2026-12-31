"""Live PostgreSQL tests for assignment-scoped aggregate teacher progress."""

from __future__ import annotations

import os
import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from api.db.models.communications import Notification
from api.db.models.identity import (
    School,
    SchoolMembership,
    TeacherProfile,
    TeacherStudentAssignment,
    User,
    UserRole,
)
from api.db.models.learning import Quiz, QuizAttempt, StudyPlan, StudyPlanItem
from api.db.session import set_rls_user_context

pytestmark = pytest.mark.integration


def _integration_url() -> str | None:
    url = os.getenv("INTEGRATION_DATABASE_URL")
    if not url:
        return None
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+asyncpg://", 1)
    return url


@pytest.mark.asyncio
async def test_teacher_progress_requires_active_assignment_and_verified_school_scope():
    database_url = _integration_url()
    if not database_url:
        pytest.skip("No INTEGRATION_DATABASE_URL configured; skipping live RLS integration test.")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    now = datetime.now(UTC)
    today = date.today()

    teacher_id = uuid.uuid4()
    student_id = uuid.uuid4()
    pending_student_id = uuid.uuid4()
    other_teacher_id = uuid.uuid4()
    school_teacher_id = uuid.uuid4()
    school_student_id = uuid.uuid4()
    school_id = uuid.uuid4()
    quiz_id = uuid.uuid4()
    plan_id = uuid.uuid4()
    active_assignment_id = uuid.uuid4()
    escalation_notification_id = uuid.uuid4()

    user_ids = [
        teacher_id,
        student_id,
        pending_student_id,
        other_teacher_id,
        school_teacher_id,
        school_student_id,
    ]

    try:
        try:
            async with engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
                can_set_runtime_role = (
                    await connection.execute(
                        text("SELECT pg_has_role(current_user, 'gilani_runtime', 'SET')")
                    )
                ).scalar_one()
                if not can_set_runtime_role:
                    pytest.skip(
                        "Connected database role cannot SET ROLE gilani_runtime; "
                        "live teacher-progress RLS test requires an appropriately configured role."
                    )
        except pytest.skip.Exception:
            raise
        except Exception as exc:
            pytest.skip(f"PostgreSQL not reachable: {exc}")

        async with AsyncSession(engine, expire_on_commit=False) as setup:
            setup.add_all(
                [
                    User(
                        id=teacher_id,
                        email=f"{teacher_id}@test.local",
                        status="active",
                        email_verified_at=now,
                    ),
                    User(id=student_id, email=f"{student_id}@test.local", status="active"),
                    User(
                        id=pending_student_id,
                        email=f"{pending_student_id}@test.local",
                        status="active",
                    ),
                    User(
                        id=other_teacher_id,
                        email=f"{other_teacher_id}@test.local",
                        status="active",
                        email_verified_at=now,
                    ),
                    User(
                        id=school_teacher_id,
                        email=f"{school_teacher_id}@test.local",
                        status="active",
                        email_verified_at=now,
                    ),
                    User(
                        id=school_student_id,
                        email=f"{school_student_id}@test.local",
                        status="active",
                    ),
                ]
            )
            # Insert parent users before rows that reference them; SQLAlchemy does not
            # infer dependency ordering for these models without mapped relationships.
            await setup.flush()
            setup.add_all(
                [
                    UserRole(id=uuid.uuid4(), user_id=teacher_id, role_key="teacher"),
                    UserRole(id=uuid.uuid4(), user_id=student_id, role_key="student"),
                    UserRole(id=uuid.uuid4(), user_id=pending_student_id, role_key="student"),
                    UserRole(id=uuid.uuid4(), user_id=other_teacher_id, role_key="teacher"),
                    UserRole(id=uuid.uuid4(), user_id=school_teacher_id, role_key="teacher"),
                    UserRole(id=uuid.uuid4(), user_id=school_student_id, role_key="student"),
                    TeacherProfile(
                        user_id=teacher_id,
                        application_type="independent",
                        school_id=None,
                        subjects=["Mathematics"],
                        qualifications=[],
                        years_experience=3,
                        professional_bio="Independent teacher for RLS integration testing.",
                        verification_status="verified",
                        approved_at=now,
                    ),
                    TeacherProfile(
                        user_id=other_teacher_id,
                        application_type="independent",
                        school_id=None,
                        subjects=[],
                        qualifications=[],
                        years_experience=1,
                        professional_bio="Unassigned teacher for RLS integration testing.",
                        verification_status="verified",
                        approved_at=now,
                    ),
                    TeacherProfile(
                        user_id=school_teacher_id,
                        application_type="school",
                        school_id=school_id,
                        subjects=["Science"],
                        qualifications=[],
                        years_experience=5,
                        professional_bio="School teacher for RLS integration testing.",
                        verification_status="verified",
                        approved_at=now,
                    ),
                    School(
                        id=school_id,
                        name="Suspended Test School",
                        slug=f"suspended-test-{school_id.hex[:12]}",
                        status="suspended",
                    ),
                    SchoolMembership(
                        id=uuid.uuid4(),
                        school_id=school_id,
                        user_id=school_teacher_id,
                        member_role="teacher",
                        status="active",
                    ),
                    SchoolMembership(
                        id=uuid.uuid4(),
                        school_id=school_id,
                        user_id=school_student_id,
                        member_role="student",
                        status="active",
                    ),
                    TeacherStudentAssignment(
                        id=active_assignment_id,
                        teacher_id=teacher_id,
                        student_id=student_id,
                        school_id=None,
                        requested_by=teacher_id,
                        status="active",
                        accepted_at=now,
                    ),
                    TeacherStudentAssignment(
                        id=uuid.uuid4(),
                        teacher_id=teacher_id,
                        student_id=pending_student_id,
                        school_id=None,
                        requested_by=teacher_id,
                        status="pending",
                    ),
                    TeacherStudentAssignment(
                        id=uuid.uuid4(),
                        teacher_id=school_teacher_id,
                        student_id=school_student_id,
                        school_id=school_id,
                        requested_by=school_teacher_id,
                        status="active",
                        accepted_at=now,
                    ),
                    Quiz(
                        id=quiz_id,
                        user_id=student_id,
                        topic="Private quiz topic",
                        difficulty="medium",
                        questions=[{"question": "Private question text"}],
                    ),
                    QuizAttempt(
                        id=uuid.uuid4(),
                        quiz_id=quiz_id,
                        user_id=student_id,
                        answers={"private_answer": "A"},
                        score=8,
                        total=10,
                    ),
                    StudyPlan(
                        id=plan_id,
                        user_id=student_id,
                        goal="Private study goal",
                    ),
                    StudyPlanItem(
                        id=uuid.uuid4(),
                        study_plan_id=plan_id,
                        user_id=student_id,
                        scheduled_date=today - timedelta(days=1),
                        subject="Private subject",
                        topic="Private completed topic",
                        duration_minutes=30,
                        completed=True,
                    ),
                    StudyPlanItem(
                        id=uuid.uuid4(),
                        study_plan_id=plan_id,
                        user_id=student_id,
                        scheduled_date=today + timedelta(days=1),
                        subject="Private subject",
                        topic="Private upcoming topic",
                        duration_minutes=30,
                        completed=False,
                    ),
                ]
            )
            setup.add(
                Notification(
                    id=escalation_notification_id,
                    user_id=teacher_id,
                    student_id=student_id,
                    title="New Student Escalation",
                    body="A student requested help.",
                    type="escalation",
                )
            )
            await setup.commit()

        try:
            async with AsyncSession(engine, expire_on_commit=False) as teacher_session:
                await teacher_session.execute(text("SET LOCAL ROLE gilani_runtime"))
                await set_rls_user_context(teacher_session, teacher_id)

                initial_notice = (
                    await teacher_session.execute(
                        text(
                            "SELECT id FROM communications.notifications "
                            "WHERE id = :notification_id"
                        ),
                        {"notification_id": escalation_notification_id},
                    )
                ).scalar_one_or_none()
                assert initial_notice == escalation_notification_id

                raw_attempts = (
                    (
                        await teacher_session.execute(
                            select(QuizAttempt).where(QuizAttempt.user_id == student_id)
                        )
                    )
                    .scalars()
                    .all()
                )
                assert raw_attempts == []

                summary = (
                    await teacher_session.execute(
                        text("SELECT identity.teacher_student_progress_summary(:student_id)"),
                        {"student_id": student_id},
                    )
                ).scalar_one()

                assert summary["student_id"] == str(student_id)
                assert summary["quiz_attempts"] == 1
                assert float(summary["quiz_average_accuracy_percent"]) == 80.0
                assert summary["study_tasks_completed"] == 1
                assert summary["study_tasks_total"] == 2
                assert float(summary["study_tasks_completion_percent"]) == 50.0
                assert summary["upcoming_study_tasks"] == 1
                assert summary["last_activity_at"] is not None

                active_scope = (
                    await teacher_session.execute(
                        text(
                            "SELECT identity.teacher_can_review_student(:teacher_id, :student_id)"
                        ),
                        {"teacher_id": teacher_id, "student_id": student_id},
                    )
                ).scalar_one()
                pending_scope = (
                    await teacher_session.execute(
                        text(
                            "SELECT identity.teacher_can_review_student(:teacher_id, :student_id)"
                        ),
                        {"teacher_id": teacher_id, "student_id": pending_student_id},
                    )
                ).scalar_one()
                assert active_scope is True
                assert pending_scope is False
                assert "answers" not in summary
                assert "topics" not in summary
                assert "goal" not in summary

                pending_summary = (
                    await teacher_session.execute(
                        text("SELECT identity.teacher_student_progress_summary(:student_id)"),
                        {"student_id": pending_student_id},
                    )
                ).scalar_one()
                assert pending_summary is None

                await set_rls_user_context(teacher_session, other_teacher_id)
                unrelated_summary = (
                    await teacher_session.execute(
                        text("SELECT identity.teacher_student_progress_summary(:student_id)"),
                        {"student_id": student_id},
                    )
                ).scalar_one()
                assert unrelated_summary is None
                unrelated_scope = (
                    await teacher_session.execute(
                        text(
                            "SELECT identity.teacher_can_review_student(:teacher_id, :student_id)"
                        ),
                        {"teacher_id": other_teacher_id, "student_id": student_id},
                    )
                ).scalar_one()
                assert unrelated_scope is False

                await set_rls_user_context(teacher_session, school_teacher_id)
                suspended_school_summary = (
                    await teacher_session.execute(
                        text("SELECT identity.teacher_student_progress_summary(:student_id)"),
                        {"student_id": school_student_id},
                    )
                ).scalar_one()
                assert suspended_school_summary is None
                suspended_school_scope = (
                    await teacher_session.execute(
                        text(
                            "SELECT identity.teacher_can_review_student(:teacher_id, :student_id)"
                        ),
                        {"teacher_id": school_teacher_id, "student_id": school_student_id},
                    )
                ).scalar_one()
                assert suspended_school_scope is False

                # Revoking the student's consent must immediately remove teacher
                # access to aggregate progress, even though learning data remains.
                async with AsyncSession(engine, expire_on_commit=False) as admin_session:
                    # Exercise the student's permitted revocation path; the database
                    # trigger rejects status changes without an authorized actor.
                    await set_rls_user_context(admin_session, student_id)
                    await admin_session.execute(
                        text(
                            """
                            UPDATE identity.teacher_student_assignments
                            SET status = 'revoked', ended_at = :ended_at
                            WHERE id = :assignment_id
                            """
                        ),
                        {
                            "ended_at": datetime.now(UTC),
                            "assignment_id": active_assignment_id,
                        },
                    )
                    after_revoke_scope = (
                        await admin_session.execute(
                            text(
                                "SELECT identity.teacher_can_review_student("
                                ":teacher_id, :student_id)"
                            ),
                            {"teacher_id": teacher_id, "student_id": student_id},
                        )
                    ).scalar_one()
                    assert after_revoke_scope is False
                    await admin_session.commit()

                await set_rls_user_context(teacher_session, teacher_id)
                revoked_summary = (
                    await teacher_session.execute(
                        text("SELECT identity.teacher_student_progress_summary(:student_id)"),
                        {"student_id": student_id},
                    )
                ).scalar_one()
                assert revoked_summary is None
                revoked_notice = (
                    await teacher_session.execute(
                        text(
                            "SELECT id FROM communications.notifications "
                            "WHERE id = :notification_id"
                        ),
                        {"notification_id": escalation_notification_id},
                    )
                ).scalar_one_or_none()
                assert revoked_notice is None
        finally:
            async with AsyncSession(engine, expire_on_commit=False) as cleanup:
                await cleanup.execute(delete(User).where(User.id.in_(user_ids)))
                await cleanup.execute(delete(School).where(School.id == school_id))
                await cleanup.commit()
    finally:
        await engine.dispose()
