from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from api.db.models.communications import Notification
from api.db.models.identity import (
    School,
    SchoolMembership,
    TeacherProfile,
    TeacherStudentAssignment,
    User,
    UserProfile,
    UserRole,
)
from api.db.models.learning import Conversation, Escalation, Message
from api.db.session import set_rls_service_context, set_rls_user_context

pytestmark = pytest.mark.integration


def _live_database_url() -> str | None:
    url = os.getenv("INTEGRATION_DATABASE_URL")
    if not url:
        return None
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+asyncpg://", 1)
    return url


@pytest.mark.asyncio
async def test_school_roster_isolated_by_verified_membership():
    db_url = _live_database_url()
    if not db_url:
        pytest.skip("No INTEGRATION_DATABASE_URL configured; skipping live school RLS test.")

    engine = create_async_engine(db_url, pool_pre_ping=True)
    school_a_id = uuid.uuid4()
    school_b_id = uuid.uuid4()
    teacher_id = uuid.uuid4()
    unverified_teacher_id = uuid.uuid4()
    admin_id = uuid.uuid4()
    independent_teacher_id = uuid.uuid4()
    active_student_id = uuid.uuid4()
    pending_student_id = uuid.uuid4()
    other_school_student_id = uuid.uuid4()
    assigned_conversation_id = uuid.uuid4()
    unassigned_conversation_id = uuid.uuid4()
    student_created_conversation_id = uuid.uuid4()
    invalid_student_conversation_id = uuid.uuid4()
    assigned_escalation_id = uuid.uuid4()
    unassigned_escalation_id = uuid.uuid4()
    created_escalation_id = uuid.uuid4()
    teacher_assignment_id = uuid.uuid4()
    revoked_assignment_id = uuid.uuid4()
    database_ready = False

    try:
        try:
            async with engine.connect() as conn:
                can_set_runtime_role = (
                    await conn.execute(
                        text("SELECT pg_has_role(current_user, 'gilani_runtime', 'SET')")
                    )
                ).scalar_one()
                if not can_set_runtime_role:
                    pytest.skip(
                        "Connected database role cannot SET ROLE gilani_runtime; "
                        "school RLS integration test requires an appropriately configured "
                        "test role."
                    )
                database_ready = True
        except pytest.skip.Exception:
            raise
        except Exception as exc:
            pytest.skip(f"PostgreSQL not reachable: {exc}")

        async with AsyncSession(engine, expire_on_commit=False) as setup:
            setup.add_all(
                [
                    User(
                        id=teacher_id,
                        email=f"{teacher_id}@school-test.local",
                        status="active",
                        email_verified_at=datetime.now(UTC),
                    ),
                    User(
                        id=unverified_teacher_id,
                        email=f"{unverified_teacher_id}@school-test.local",
                        status="active",
                    ),
                    User(
                        id=admin_id,
                        email=f"{admin_id}@school-test.local",
                        status="active",
                        email_verified_at=datetime.now(UTC),
                    ),
                    User(
                        id=independent_teacher_id,
                        email=f"{independent_teacher_id}@school-test.local",
                        status="active",
                    ),
                    User(
                        id=active_student_id,
                        email=f"{active_student_id}@school-test.local",
                        status="active",
                    ),
                    User(
                        id=pending_student_id,
                        email=f"{pending_student_id}@school-test.local",
                        status="active",
                    ),
                    User(
                        id=other_school_student_id,
                        email=f"{other_school_student_id}@school-test.local",
                        status="active",
                    ),
                    School(
                        id=school_a_id,
                        name="School RLS A",
                        slug=f"school-rls-{school_a_id.hex}",
                        country="KE",
                        status="verified",
                    ),
                    School(
                        id=school_b_id,
                        name="School RLS B",
                        slug=f"school-rls-{school_b_id.hex}",
                        country="KE",
                        status="verified",
                    ),
                ]
            )
            await setup.flush()

            setup.add_all(
                [
                    UserRole(id=uuid.uuid4(), user_id=teacher_id, role_key="teacher"),
                    UserRole(id=uuid.uuid4(), user_id=unverified_teacher_id, role_key="teacher"),
                    UserRole(id=uuid.uuid4(), user_id=admin_id, role_key="admin"),
                    UserRole(
                        id=uuid.uuid4(),
                        user_id=independent_teacher_id,
                        role_key="teacher",
                    ),
                    UserRole(id=uuid.uuid4(), user_id=active_student_id, role_key="student"),
                    UserRole(id=uuid.uuid4(), user_id=pending_student_id, role_key="student"),
                    UserRole(
                        id=uuid.uuid4(),
                        user_id=other_school_student_id,
                        role_key="student",
                    ),
                    TeacherProfile(
                        user_id=teacher_id,
                        application_type="school",
                        school_id=school_a_id,
                        professional_bio="Verified school teacher for RLS integration tests.",
                        verification_status="verified",
                    ),
                    TeacherProfile(
                        user_id=unverified_teacher_id,
                        application_type="school",
                        school_id=school_a_id,
                        professional_bio="Profile verified but account email is not verified.",
                        verification_status="verified",
                    ),
                    TeacherProfile(
                        user_id=independent_teacher_id,
                        application_type="independent",
                        school_id=None,
                        professional_bio="Verified independent teacher for RLS integration tests.",
                        verification_status="verified",
                    ),
                    UserProfile(
                        user_id=active_student_id,
                        display_name="Active School Student",
                        grade_level="Form 2",
                        curriculum="KCSE",
                    ),
                    UserProfile(
                        user_id=pending_student_id,
                        display_name="Pending School Student",
                        grade_level="Form 3",
                        curriculum="KCSE",
                    ),
                    UserProfile(
                        user_id=other_school_student_id,
                        display_name="Other School Student",
                        grade_level="Form 4",
                        curriculum="KCSE",
                    ),
                ]
            )
            await setup.flush()

            setup.add_all(
                [
                    SchoolMembership(
                        id=uuid.uuid4(),
                        school_id=school_a_id,
                        user_id=teacher_id,
                        member_role="teacher",
                        status="active",
                    ),
                    SchoolMembership(
                        id=uuid.uuid4(),
                        school_id=school_a_id,
                        user_id=unverified_teacher_id,
                        member_role="teacher",
                        status="active",
                    ),
                    SchoolMembership(
                        id=uuid.uuid4(),
                        school_id=school_a_id,
                        user_id=active_student_id,
                        member_role="student",
                        status="active",
                        reviewed_by=admin_id,
                        reviewed_at=datetime.now(UTC),
                    ),
                    SchoolMembership(
                        id=uuid.uuid4(),
                        school_id=school_a_id,
                        user_id=pending_student_id,
                        member_role="student",
                        status="pending",
                    ),
                    SchoolMembership(
                        id=uuid.uuid4(),
                        school_id=school_b_id,
                        user_id=other_school_student_id,
                        member_role="student",
                        status="active",
                    ),
                ]
            )
            await setup.flush()
            setup.add_all(
                [
                    TeacherStudentAssignment(
                        id=teacher_assignment_id,
                        teacher_id=teacher_id,
                        student_id=active_student_id,
                        school_id=school_a_id,
                        requested_by=teacher_id,
                        status="pending",
                    ),
                    TeacherStudentAssignment(
                        id=revoked_assignment_id,
                        teacher_id=teacher_id,
                        student_id=active_student_id,
                        school_id=school_a_id,
                        requested_by=teacher_id,
                        status="revoked",
                        ended_at=datetime.now(UTC),
                    ),
                ]
            )
            await setup.flush()
            setup.add_all(
                [
                    Conversation(
                        id=assigned_conversation_id,
                        user_id=active_student_id,
                        title="Assigned escalation",
                    ),
                    Conversation(
                        id=unassigned_conversation_id,
                        user_id=active_student_id,
                        title="Unassigned escalation",
                    ),
                    Conversation(
                        id=student_created_conversation_id,
                        user_id=active_student_id,
                        title="Student-created escalation",
                    ),
                    Conversation(
                        id=invalid_student_conversation_id,
                        user_id=active_student_id,
                        title="Invalid student escalation",
                    ),
                ]
            )
            await setup.flush()
            setup.add_all(
                [
                    Message(
                        id=uuid.uuid4(),
                        conversation_id=assigned_conversation_id,
                        user_id=active_student_id,
                        role="user",
                        content="Assigned private student message.",
                    ),
                    Message(
                        id=uuid.uuid4(),
                        conversation_id=unassigned_conversation_id,
                        user_id=active_student_id,
                        role="user",
                        content="Unassigned private student message.",
                    ),
                    Escalation(
                        id=assigned_escalation_id,
                        conversation_id=assigned_conversation_id,
                        user_id=active_student_id,
                        reviewer_id=teacher_id,
                        status="open",
                        reason="Please review this assigned session.",
                    ),
                    Escalation(
                        id=unassigned_escalation_id,
                        conversation_id=unassigned_conversation_id,
                        user_id=active_student_id,
                        reviewer_id=None,
                        status="open",
                        reason="Please review this unassigned session.",
                    ),
                ]
            )
            await setup.commit()

        async with AsyncSession(engine, expire_on_commit=False) as student_notification_session:
            await student_notification_session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(student_notification_session, active_student_id)
            student_notification_session.add_all(
                [
                    Notification(
                        id=uuid.uuid4(),
                        user_id=teacher_id,
                        title="New Student Escalation",
                        body="A student requested review.",
                        type="escalation",
                        link="/teacher/escalations",
                        read=False,
                        created_at=datetime.now(UTC),
                    ),
                    Notification(
                        id=uuid.uuid4(),
                        user_id=admin_id,
                        title="New Student Escalation",
                        body="An unassigned student escalation needs review.",
                        type="escalation",
                        link="/admin/escalations",
                        read=False,
                        created_at=datetime.now(UTC),
                    ),
                ]
            )
            await student_notification_session.commit()

        async with AsyncSession(engine, expire_on_commit=False) as teacher_session:
            await teacher_session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(teacher_session, teacher_id)

            visible_memberships = (
                (
                    await teacher_session.execute(
                        text(
                            """
                            SELECT user_id
                            FROM identity.school_memberships
                            WHERE school_id = :school_id
                              AND member_role = 'student'
                            """
                        ),
                        {"school_id": school_a_id},
                    )
                )
                .scalars()
                .all()
            )
            assert visible_memberships == []

            roster_rows = (
                (
                    await teacher_session.execute(
                        text(
                            """
                            SELECT student_id, display_name, grade_level, curriculum
                            FROM identity.list_school_student_roster(
                                :school_id, NULL, 100, 0
                            )
                            """
                        ),
                        {"school_id": school_a_id},
                    )
                )
                .mappings()
                .all()
            )
            assert [row["student_id"] for row in roster_rows] == [active_student_id]
            assert roster_rows[0]["display_name"] == "Active School Student"
            assert roster_rows[0]["grade_level"] == "Form 2"

            same_school_scope = (
                await teacher_session.execute(
                    text("SELECT identity.teacher_can_review_student(:teacher_id, :student_id)"),
                    {"teacher_id": teacher_id, "student_id": active_student_id},
                )
            ).scalar_one()
            other_school_scope = (
                await teacher_session.execute(
                    text("SELECT identity.teacher_can_review_student(:teacher_id, :student_id)"),
                    {"teacher_id": teacher_id, "student_id": other_school_student_id},
                )
            ).scalar_one()
            assert same_school_scope is True
            assert other_school_scope is False

            visible_escalations = (
                (
                    await teacher_session.execute(
                        text(
                            "SELECT id FROM learning.escalations "
                            "WHERE id IN (:assigned_id, :unassigned_id)"
                        ),
                        {
                            "assigned_id": assigned_escalation_id,
                            "unassigned_id": unassigned_escalation_id,
                        },
                    )
                )
                .scalars()
                .all()
            )
            assert visible_escalations == [assigned_escalation_id]

            visible_conversations = (
                (
                    await teacher_session.execute(
                        text(
                            "SELECT id FROM learning.conversations "
                            "WHERE id IN (:assigned_id, :unassigned_id)"
                        ),
                        {
                            "assigned_id": assigned_conversation_id,
                            "unassigned_id": unassigned_conversation_id,
                        },
                    )
                )
                .scalars()
                .all()
            )
            assert visible_conversations == [assigned_conversation_id]

            visible_messages = (
                (
                    await teacher_session.execute(
                        text(
                            "SELECT conversation_id FROM learning.messages "
                            "WHERE conversation_id IN (:assigned_id, :unassigned_id)"
                        ),
                        {
                            "assigned_id": assigned_conversation_id,
                            "unassigned_id": unassigned_conversation_id,
                        },
                    )
                )
                .scalars()
                .all()
            )
            assert visible_messages == [assigned_conversation_id]

            visible_student_profiles = (
                (
                    await teacher_session.execute(
                        text(
                            "SELECT user_id FROM identity.user_profiles WHERE user_id = :student_id"
                        ),
                        {"student_id": active_student_id},
                    )
                )
                .scalars()
                .all()
            )
            assert visible_student_profiles == [active_student_id]

            teacher_session.add(
                Notification(
                    id=uuid.uuid4(),
                    user_id=active_student_id,
                    title="Teacher connection request",
                    body="A verified teacher requested a learning relationship.",
                    type="teacher_assignment",
                    link="/app/teachers",
                    read=False,
                    created_at=datetime.now(UTC),
                )
            )
            await teacher_session.flush()

            other_school_rows = (
                await teacher_session.execute(
                    text(
                        """
                        SELECT student_id
                        FROM identity.list_school_student_roster(
                            :school_id, NULL, 100, 0
                        )
                        """
                    ),
                    {"school_id": school_b_id},
                )
            ).all()
            assert other_school_rows == []

            await teacher_session.execute(
                text(
                    "UPDATE learning.escalations SET status = 'in_review' WHERE id = :escalation_id"
                ),
                {"escalation_id": assigned_escalation_id},
            )
            await teacher_session.execute(
                text(
                    "UPDATE learning.escalations SET status = 'resolved', "
                    "resolved_at = now() WHERE id = :escalation_id"
                ),
                {"escalation_id": assigned_escalation_id},
            )
            teacher_session.add(
                Message(
                    id=uuid.uuid4(),
                    conversation_id=assigned_conversation_id,
                    user_id=active_student_id,
                    role="assistant",
                    content="Review guidance for the student.",
                )
            )
            teacher_session.add(
                Notification(
                    id=uuid.uuid4(),
                    user_id=active_student_id,
                    title="Teacher review available",
                    body="Your teacher has responded.",
                    type="escalation",
                    link="/teacher/escalations",
                    read=False,
                    created_at=datetime.now(UTC),
                )
            )
            await teacher_session.commit()

        async with AsyncSession(engine, expire_on_commit=False) as student_session:
            await student_session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(student_session, active_student_id)
            own_escalation_ids = (
                (
                    await student_session.execute(
                        text(
                            "SELECT id FROM learning.escalations "
                            "WHERE id IN (:assigned_id, :unassigned_id)"
                        ),
                        {
                            "assigned_id": assigned_escalation_id,
                            "unassigned_id": unassigned_escalation_id,
                        },
                    )
                )
                .scalars()
                .all()
            )
            assert set(own_escalation_ids) == {
                assigned_escalation_id,
                unassigned_escalation_id,
            }
            student_side_scope = (
                await student_session.execute(
                    text("SELECT identity.teacher_can_review_student(:teacher_id, :student_id)"),
                    {"teacher_id": teacher_id, "student_id": active_student_id},
                )
            ).scalar_one()
            assert student_side_scope is True

            inserted_escalation_id = (
                await student_session.execute(
                    text(
                        """
                        INSERT INTO learning.escalations (
                            id, conversation_id, user_id, reviewer_id, status, reason,
                            created_at, updated_at
                        ) VALUES (
                            :id, :conversation_id, :user_id, :reviewer_id, 'open',
                            'A valid student escalation.', now(), now()
                        )
                        RETURNING id
                        """
                    ),
                    {
                        "id": created_escalation_id,
                        "conversation_id": student_created_conversation_id,
                        "user_id": active_student_id,
                        "reviewer_id": teacher_id,
                    },
                )
            ).scalar_one()
            assert inserted_escalation_id == created_escalation_id

            await student_session.execute(
                text(
                    "UPDATE identity.teacher_student_assignments "
                    "SET status = 'active', accepted_at = now() "
                    "WHERE id = :assignment_id"
                ),
                {"assignment_id": teacher_assignment_id},
            )
            student_session.add(
                Notification(
                    id=uuid.uuid4(),
                    user_id=teacher_id,
                    title="Teacher request accepted",
                    body="The student accepted the relationship.",
                    type="teacher_assignment",
                    link="/teacher/learners",
                    read=False,
                    created_at=datetime.now(UTC),
                )
            )
            await student_session.commit()

        # Ending the accepted relationship must unassign every existing case
        # from this teacher without deleting the student's escalation history.
        async with AsyncSession(engine, expire_on_commit=False) as revoke_session:
            await revoke_session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(revoke_session, active_student_id)
            await revoke_session.execute(
                text(
                    "UPDATE identity.teacher_student_assignments "
                    "SET status = 'revoked', ended_at = now() "
                    "WHERE id = :assignment_id"
                ),
                {"assignment_id": teacher_assignment_id},
            )
            await revoke_session.commit()

        async with AsyncSession(engine, expire_on_commit=False) as former_teacher_session:
            await former_teacher_session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(former_teacher_session, teacher_id)

            hidden_escalations = (
                await former_teacher_session.execute(
                    text(
                        "SELECT id FROM learning.escalations "
                        "WHERE id IN (:assigned_id, :created_id)"
                    ),
                    {
                        "assigned_id": assigned_escalation_id,
                        "created_id": created_escalation_id,
                    },
                )
            ).scalars().all()
            hidden_conversations = (
                await former_teacher_session.execute(
                    text(
                        "SELECT id FROM learning.conversations "
                        "WHERE id IN (:assigned_id, :created_id)"
                    ),
                    {
                        "assigned_id": assigned_conversation_id,
                        "created_id": student_created_conversation_id,
                    },
                )
            ).scalars().all()
            hidden_messages = (
                await former_teacher_session.execute(
                    text(
                        "SELECT id FROM learning.messages "
                        "WHERE conversation_id IN (:assigned_id, :created_id)"
                    ),
                    {
                        "assigned_id": assigned_conversation_id,
                        "created_id": student_created_conversation_id,
                    },
                )
            ).scalars().all()
            hidden_profile = (
                await former_teacher_session.execute(
                    text(
                        "SELECT user_id FROM identity.user_profiles "
                        "WHERE user_id = :student_id"
                    ),
                    {"student_id": active_student_id},
                )
            ).scalars().all()
            revoked_progress = (
                await former_teacher_session.execute(
                    text(
                        "SELECT identity.teacher_student_progress_summary(:student_id)"
                    ),
                    {"student_id": active_student_id},
                )
            ).scalar_one()

            assert hidden_escalations == []
            assert hidden_conversations == []
            assert hidden_messages == []
            assert hidden_profile == []
            assert revoked_progress is None

        # Student ownership and administrator audit access remain intact.
        async with AsyncSession(engine, expire_on_commit=False) as retained_student_session:
            await retained_student_session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(retained_student_session, active_student_id)
            retained_escalations = (
                await retained_student_session.execute(
                    text(
                        "SELECT id FROM learning.escalations "
                        "WHERE id IN (:assigned_id, :created_id)"
                    ),
                    {
                        "assigned_id": assigned_escalation_id,
                        "created_id": created_escalation_id,
                    },
                )
            ).scalars().all()
            retained_conversations = (
                await retained_student_session.execute(
                    text(
                        "SELECT id FROM learning.conversations "
                        "WHERE id IN (:assigned_id, :created_id)"
                    ),
                    {
                        "assigned_id": assigned_conversation_id,
                        "created_id": student_created_conversation_id,
                    },
                )
            ).scalars().all()
            retained_messages = (
                await retained_student_session.execute(
                    text(
                        "SELECT id FROM learning.messages "
                        "WHERE conversation_id IN (:assigned_id, :created_id)"
                    ),
                    {
                        "assigned_id": assigned_conversation_id,
                        "created_id": student_created_conversation_id,
                    },
                )
            ).scalars().all()
            assert set(retained_escalations) == {
                assigned_escalation_id,
                created_escalation_id,
            }
            assert set(retained_conversations) == {
                assigned_conversation_id,
                student_created_conversation_id,
            }
            assert len(retained_messages) == 2

        async with AsyncSession(engine, expire_on_commit=False) as admin_audit_session:
            await admin_audit_session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(admin_audit_session, admin_id)
            retained_admin_cases = (
                await admin_audit_session.execute(
                    text(
                        "SELECT id, reviewer_id, status, reason FROM learning.escalations "
                        "WHERE id IN (:assigned_id, :created_id)"
                    ),
                    {
                        "assigned_id": assigned_escalation_id,
                        "created_id": created_escalation_id,
                    },
                )
            ).all()
            retained_assignment = (
                await admin_audit_session.execute(
                    text(
                        "SELECT status FROM identity.teacher_student_assignments "
                        "WHERE id = :assignment_id"
                    ),
                    {"assignment_id": teacher_assignment_id},
                )
            ).scalar_one()
            assert {row.id for row in retained_admin_cases} == {
                assigned_escalation_id,
                created_escalation_id,
            }
            assert all(row.reviewer_id is None for row in retained_admin_cases)
            assert any(
                row.id == assigned_escalation_id
                and row.status == "resolved"
                and row.reason == "Please review this assigned session."
                for row in retained_admin_cases
            )
            assert retained_assignment == "revoked"

        async with AsyncSession(
            engine, expire_on_commit=False
        ) as invalid_status_escalation_session:
            await invalid_status_escalation_session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(invalid_status_escalation_session, active_student_id)
            with pytest.raises(DBAPIError):
                await invalid_status_escalation_session.execute(
                    text(
                        """
                        INSERT INTO learning.escalations (
                            id, conversation_id, user_id, reviewer_id, status,
                            created_at, updated_at
                        ) VALUES (
                            :id, :conversation_id, :user_id, :reviewer_id, 'resolved',
                            now(), now()
                        )
                        """
                    ),
                    {
                        "id": uuid.uuid4(),
                        "conversation_id": invalid_student_conversation_id,
                        "user_id": active_student_id,
                        "reviewer_id": teacher_id,
                    },
                )

        async with AsyncSession(
            engine, expire_on_commit=False
        ) as invalid_reviewer_escalation_session:
            await invalid_reviewer_escalation_session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(invalid_reviewer_escalation_session, active_student_id)
            with pytest.raises(DBAPIError):
                await invalid_reviewer_escalation_session.execute(
                    text(
                        """
                        INSERT INTO learning.escalations (
                            id, conversation_id, user_id, reviewer_id, status,
                            created_at, updated_at
                        ) VALUES (
                            :id, :conversation_id, :user_id, :reviewer_id, 'open',
                            now(), now()
                        )
                        """
                    ),
                    {
                        "id": uuid.uuid4(),
                        "conversation_id": invalid_student_conversation_id,
                        "user_id": active_student_id,
                        "reviewer_id": unverified_teacher_id,
                    },
                )

        async with AsyncSession(
            engine, expire_on_commit=False
        ) as unauthorized_notification_session:
            await unauthorized_notification_session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(unauthorized_notification_session, active_student_id)
            unauthorized_notification_session.add(
                Notification(
                    id=uuid.uuid4(),
                    user_id=independent_teacher_id,
                    title="Unauthorized escalation",
                    body="This recipient has no review scope.",
                    type="escalation",
                    link="/teacher/escalations",
                    read=False,
                    created_at=datetime.now(UTC),
                )
            )
            with pytest.raises(DBAPIError):
                await unauthorized_notification_session.commit()
            await unauthorized_notification_session.rollback()

        async with AsyncSession(
            engine, expire_on_commit=False
        ) as unauthorized_assignment_notification_session:
            await unauthorized_assignment_notification_session.execute(
                text("SET LOCAL ROLE gilani_runtime")
            )
            await set_rls_user_context(
                unauthorized_assignment_notification_session, active_student_id
            )
            unauthorized_assignment_notification_session.add(
                Notification(
                    id=uuid.uuid4(),
                    user_id=independent_teacher_id,
                    title="Unauthorized teacher notification",
                    body="There is no relationship with this recipient.",
                    type="teacher_assignment",
                    link="/teacher/learners",
                    read=False,
                    created_at=datetime.now(UTC),
                )
            )
            with pytest.raises(DBAPIError):
                await unauthorized_assignment_notification_session.commit()
            await unauthorized_assignment_notification_session.rollback()

        school_notification_id = uuid.uuid4()
        async with AsyncSession(
            engine, expire_on_commit=False
        ) as unauthorized_school_notification_session:
            await unauthorized_school_notification_session.execute(
                text("SET LOCAL ROLE gilani_runtime")
            )
            await set_rls_user_context(unauthorized_school_notification_session, active_student_id)
            # A pooled connection must not retain a trusted worker's context.
            await unauthorized_school_notification_session.execute(
                text("SELECT set_config('app.service_context', '', true)")
            )
            unauthorized_school_notification_session.add(
                Notification(
                    id=school_notification_id,
                    user_id=active_student_id,
                    title="Unauthorized school update",
                    body="A student cannot create school membership notifications.",
                    type="school_membership",
                    link="/app/school",
                    read=False,
                    created_at=datetime.now(UTC),
                )
            )
            try:
                await unauthorized_school_notification_session.commit()
            except DBAPIError:
                await unauthorized_school_notification_session.rollback()

        async with AsyncSession(engine, expire_on_commit=False) as notification_verify_session:
            inserted_notification = await notification_verify_session.execute(
                text("SELECT id FROM communications.notifications WHERE id = :notification_id"),
                {"notification_id": school_notification_id},
            )
            assert inserted_notification.scalar_one_or_none() is None

        async with AsyncSession(engine, expire_on_commit=False) as contact_notification_session:
            await contact_notification_session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_service_context(contact_notification_session, "contact_form")
            contact_notification_session.add(
                Notification(
                    id=uuid.uuid4(),
                    user_id=admin_id,
                    title="New contact inquiry",
                    body="A public contact inquiry was submitted.",
                    type="contact",
                    link="/admin/communications",
                    read=False,
                    created_at=datetime.now(UTC),
                )
            )
            await contact_notification_session.commit()

        async with AsyncSession(engine, expire_on_commit=False) as admin_session:
            await admin_session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(admin_session, admin_id)
            admin_unassigned = (
                await admin_session.execute(
                    text("SELECT id FROM learning.escalations WHERE id = :id"),
                    {"id": unassigned_escalation_id},
                )
            ).scalar_one()
            assert admin_unassigned == unassigned_escalation_id
            await admin_session.execute(
                text(
                    "UPDATE identity.school_memberships "
                    "SET status = 'revoked', reviewed_by = :admin_id, reviewed_at = now() "
                    "WHERE school_id = :school_id AND user_id = :student_id "
                    "AND member_role = 'student'"
                ),
                {
                    "admin_id": admin_id,
                    "school_id": school_a_id,
                    "student_id": active_student_id,
                },
            )
            admin_session.add_all(
                [
                    Notification(
                        id=uuid.uuid4(),
                        user_id=active_student_id,
                        title="Teacher access ended",
                        body="An administrator ended the teacher relationship.",
                        type="teacher_assignment",
                        link="/app/teachers",
                        read=False,
                        created_at=datetime.now(UTC),
                    ),
                    Notification(
                        id=uuid.uuid4(),
                        user_id=active_student_id,
                        title="School membership updated",
                        body="Your school membership was approved.",
                        type="school_membership",
                        link="/app/school",
                        read=False,
                        created_at=datetime.now(UTC),
                    ),
                    Notification(
                        id=uuid.uuid4(),
                        user_id=active_student_id,
                        title="GilaniAI announcement",
                        body="A platform update is available.",
                        type="announcement",
                        link="/app/notifications",
                        read=False,
                        created_at=datetime.now(UTC),
                    ),
                ]
            )
            await admin_session.commit()

        async with AsyncSession(engine, expire_on_commit=False) as teacher_after_revocation:
            await teacher_after_revocation.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(teacher_after_revocation, teacher_id)
            revoked_student_profiles = (
                (
                    await teacher_after_revocation.execute(
                        text(
                            "SELECT user_id FROM identity.user_profiles WHERE user_id = :student_id"
                        ),
                        {"student_id": active_student_id},
                    )
                )
                .scalars()
                .all()
            )
            assert revoked_student_profiles == []
            revoked_escalations = (
                (
                    await teacher_after_revocation.execute(
                        text("SELECT id FROM learning.escalations WHERE id = :escalation_id"),
                        {"escalation_id": assigned_escalation_id},
                    )
                )
                .scalars()
                .all()
            )
            assert revoked_escalations == []
            revoked_progress = (
                await teacher_after_revocation.execute(
                    text("SELECT identity.teacher_student_progress_summary(:student_id)"),
                    {"student_id": active_student_id},
                )
            ).scalar_one()
            assert revoked_progress is None

        async with AsyncSession(engine, expire_on_commit=False) as unverified_teacher_session:
            await unverified_teacher_session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(unverified_teacher_session, unverified_teacher_id)
            unverified_roster_rows = (
                await unverified_teacher_session.execute(
                    text(
                        """
                        SELECT student_id
                        FROM identity.list_school_student_roster(
                            :school_id, NULL, 100, 0
                        )
                        """
                    ),
                    {"school_id": school_a_id},
                )
            ).all()
            assert unverified_roster_rows == []

        async with AsyncSession(engine, expire_on_commit=False) as independent_session:
            await independent_session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(independent_session, independent_teacher_id)
            independent_rows = (
                await independent_session.execute(
                    text(
                        """
                        SELECT student_id
                        FROM identity.list_school_student_roster(
                            :school_id, NULL, 100, 0
                        )
                        """
                    ),
                    {"school_id": school_a_id},
                )
            ).all()
            assert independent_rows == []

        async with AsyncSession(engine, expire_on_commit=False) as student_session:
            await student_session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(student_session, pending_student_id)
            with pytest.raises(DBAPIError):
                await student_session.execute(
                    text(
                        """
                        UPDATE identity.school_memberships
                        SET status = 'active'
                        WHERE school_id = :school_id
                          AND user_id = :student_id
                          AND member_role = 'student'
                        """
                    ),
                    {"school_id": school_a_id, "student_id": pending_student_id},
                )
            await student_session.rollback()

        async with AsyncSession(engine, expire_on_commit=False) as verify_session:
            pending_status = (
                await verify_session.execute(
                    text(
                        """
                        SELECT status
                        FROM identity.school_memberships
                        WHERE school_id = :school_id
                          AND user_id = :student_id
                          AND member_role = 'student'
                        """
                    ),
                    {"school_id": school_a_id, "student_id": pending_student_id},
                )
            ).scalar_one()
            assert pending_status == "pending"
    finally:
        try:
            if database_ready:
                async with engine.begin() as cleanup:
                    await cleanup.execute(
                        text("DELETE FROM communications.notifications WHERE user_id = :user_id"),
                        {"user_id": unverified_teacher_id},
                    )
                    await cleanup.execute(
                        text("DELETE FROM identity.school_memberships WHERE user_id = :user_id"),
                        {"user_id": unverified_teacher_id},
                    )
                    await cleanup.execute(
                        text("DELETE FROM identity.teacher_profiles WHERE user_id = :user_id"),
                        {"user_id": unverified_teacher_id},
                    )
                    await cleanup.execute(
                        text("DELETE FROM identity.user_roles WHERE user_id = :user_id"),
                        {"user_id": unverified_teacher_id},
                    )
                    await cleanup.execute(
                        text("DELETE FROM identity.users WHERE id = :user_id"),
                        {"user_id": unverified_teacher_id},
                    )
                    await cleanup.execute(
                        text(
                            """
                            DELETE FROM communications.notifications
                            WHERE user_id IN (
                                :teacher_id, :admin_id, :independent_teacher_id, :active_student_id
                            )
                            """
                        ),
                        {
                            "teacher_id": teacher_id,
                            "admin_id": admin_id,
                            "independent_teacher_id": independent_teacher_id,
                            "active_student_id": active_student_id,
                        },
                    )
                    await cleanup.execute(
                        text(
                            """
                            DELETE FROM learning.messages
                            WHERE conversation_id IN (
                                :assigned_conversation_id, :unassigned_conversation_id
                            )
                            """
                        ),
                        {
                            "assigned_conversation_id": assigned_conversation_id,
                            "unassigned_conversation_id": unassigned_conversation_id,
                        },
                    )
                    await cleanup.execute(
                        text(
                            """
                            DELETE FROM learning.escalations
                            WHERE id IN (:assigned_id, :unassigned_id, :student_created_id)
                            """
                        ),
                        {
                            "assigned_id": assigned_escalation_id,
                            "unassigned_id": unassigned_escalation_id,
                            "student_created_id": created_escalation_id,
                        },
                    )
                    await cleanup.execute(
                        text(
                            """
                            DELETE FROM learning.conversations
                            WHERE id IN (
                                :assigned_id, :unassigned_id,
                                :student_created_id, :invalid_student_id
                            )
                            """
                        ),
                        {
                            "assigned_id": assigned_conversation_id,
                            "unassigned_id": unassigned_conversation_id,
                            "student_created_id": student_created_conversation_id,
                            "invalid_student_id": invalid_student_conversation_id,
                        },
                    )
                    await cleanup.execute(
                        text(
                            """
                            DELETE FROM identity.teacher_student_assignments
                            WHERE id IN (:assignment_id, :revoked_assignment_id)
                            """
                        ),
                        {
                            "assignment_id": teacher_assignment_id,
                            "revoked_assignment_id": revoked_assignment_id,
                        },
                    )
                    await cleanup.execute(
                        text(
                            """
                            DELETE FROM identity.school_memberships
                            WHERE user_id IN (
                                :teacher_id,
                                :admin_id,
                                :independent_teacher_id,
                                :active_student_id,
                                :pending_student_id,
                                :other_school_student_id
                            )
                            OR school_id IN (:school_a_id, :school_b_id)
                            """
                        ),
                        {
                            "teacher_id": teacher_id,
                            "admin_id": admin_id,
                            "independent_teacher_id": independent_teacher_id,
                            "active_student_id": active_student_id,
                            "pending_student_id": pending_student_id,
                            "other_school_student_id": other_school_student_id,
                            "school_a_id": school_a_id,
                            "school_b_id": school_b_id,
                        },
                    )
                    await cleanup.execute(
                        text(
                            """
                            DELETE FROM identity.teacher_profiles
                            WHERE user_id IN (:teacher_id, :independent_teacher_id)
                            """
                        ),
                        {
                            "teacher_id": teacher_id,
                            "independent_teacher_id": independent_teacher_id,
                        },
                    )
                    await cleanup.execute(
                        text(
                            """
                            DELETE FROM identity.user_profiles
                            WHERE user_id IN (
                                :active_student_id,
                                :pending_student_id,
                                :other_school_student_id
                            )
                            """
                        ),
                        {
                            "active_student_id": active_student_id,
                            "pending_student_id": pending_student_id,
                            "other_school_student_id": other_school_student_id,
                        },
                    )
                    await cleanup.execute(
                        text(
                            """
                            DELETE FROM identity.user_roles
                            WHERE user_id IN (
                                :teacher_id,
                                :admin_id,
                                :independent_teacher_id,
                                :active_student_id,
                                :pending_student_id,
                                :other_school_student_id
                            )
                            """
                        ),
                        {
                            "teacher_id": teacher_id,
                            "admin_id": admin_id,
                            "independent_teacher_id": independent_teacher_id,
                            "active_student_id": active_student_id,
                            "pending_student_id": pending_student_id,
                            "other_school_student_id": other_school_student_id,
                        },
                    )
                    await cleanup.execute(
                        text(
                            "DELETE FROM identity.schools WHERE id IN (:school_a_id, :school_b_id)"
                        ),
                        {"school_a_id": school_a_id, "school_b_id": school_b_id},
                    )
                    await cleanup.execute(
                        text(
                            """
                            DELETE FROM identity.users
                            WHERE id IN (
                                :teacher_id,
                                :admin_id,
                                :independent_teacher_id,
                                :active_student_id,
                                :pending_student_id,
                                :other_school_student_id
                            )
                            """
                        ),
                        {
                            "teacher_id": teacher_id,
                            "admin_id": admin_id,
                            "independent_teacher_id": independent_teacher_id,
                            "active_student_id": active_student_id,
                            "pending_student_id": pending_student_id,
                            "other_school_student_id": other_school_student_id,
                        },
                    )
        finally:
            await engine.dispose()
