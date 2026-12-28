"""Live PostgreSQL tests for irreversible teacher access revocation."""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from api.db.models.identity import School, SchoolMembership, TeacherProfile, User, UserRole
from api.db.models.communications import Notification
from api.db.models.learning import Conversation, Escalation, Message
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
async def test_teacher_access_does_not_return_after_membership_or_role_reactivation():
    database_url = _integration_url()
    if not database_url:
        pytest.skip("No INTEGRATION_DATABASE_URL configured; skipping live RLS test.")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    now = datetime.now(UTC)
    school_id = uuid.uuid4()
    membership_teacher_id = uuid.uuid4()
    role_teacher_id = uuid.uuid4()
    student_id = uuid.uuid4()
    admin_id = uuid.uuid4()
    membership_case_id = uuid.uuid4()
    role_case_id = uuid.uuid4()
    membership_conversation_id = uuid.uuid4()
    role_conversation_id = uuid.uuid4()
    membership_ids = [uuid.uuid4(), uuid.uuid4(), uuid.uuid4()]
    escalation_ids = [membership_case_id, role_case_id]
    conversation_ids = [membership_conversation_id, role_conversation_id]
    notification_ids = [uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), uuid.uuid4()]
    database_ready = False

    try:
        async with engine.connect() as connection:
            can_set_runtime_role = (
                await connection.execute(
                    text("SELECT pg_has_role(current_user, 'gilani_runtime', 'SET')")
                )
            ).scalar_one()
            if not can_set_runtime_role:
                pytest.skip("Database role cannot SET ROLE gilani_runtime.")
            database_ready = True

        async with AsyncSession(engine, expire_on_commit=False) as setup:
            setup.add_all(
                [
                    User(
                        id=membership_teacher_id,
                        email=f"{membership_teacher_id}@revocation-test.local",
                        status="active",
                        email_verified_at=now,
                    ),
                    User(
                        id=role_teacher_id,
                        email=f"{role_teacher_id}@revocation-test.local",
                        status="active",
                        email_verified_at=now,
                    ),
                    User(
                        id=student_id,
                        email=f"{student_id}@revocation-test.local",
                        status="active",
                    ),
                    User(
                        id=admin_id,
                        email=f"{admin_id}@revocation-test.local",
                        status="active",
                        email_verified_at=now,
                    ),
                    School(
                        id=school_id,
                        name="Teacher Revocation Test School",
                        slug=f"teacher-revocation-{school_id.hex}",
                        country="KE",
                        status="verified",
                    ),
                ]
            )
            await setup.flush()
            setup.add_all(
                [
                    UserRole(
                        id=uuid.uuid4(),
                        user_id=membership_teacher_id,
                        role_key="teacher",
                    ),
                    UserRole(
                        id=uuid.uuid4(),
                        user_id=role_teacher_id,
                        role_key="teacher",
                    ),
                    UserRole(id=uuid.uuid4(), user_id=student_id, role_key="student"),
                    UserRole(id=uuid.uuid4(), user_id=admin_id, role_key="admin"),
                    TeacherProfile(
                        user_id=membership_teacher_id,
                        application_type="school",
                        school_id=school_id,
                        subjects=["Mathematics"],
                        qualifications=[],
                        years_experience=2,
                        professional_bio="Membership revocation test teacher.",
                        verification_status="verified",
                        approved_at=now,
                    ),
                    TeacherProfile(
                        user_id=role_teacher_id,
                        application_type="school",
                        school_id=school_id,
                        subjects=["Science"],
                        qualifications=[],
                        years_experience=3,
                        professional_bio="Role revocation test teacher.",
                        verification_status="verified",
                        approved_at=now,
                    ),
                    SchoolMembership(
                        id=membership_ids[0],
                        school_id=school_id,
                        user_id=membership_teacher_id,
                        member_role="teacher",
                        status="active",
                    ),
                    SchoolMembership(
                        id=membership_ids[1],
                        school_id=school_id,
                        user_id=role_teacher_id,
                        member_role="teacher",
                        status="active",
                    ),
                    SchoolMembership(
                        id=membership_ids[2],
                        school_id=school_id,
                        user_id=student_id,
                        member_role="student",
                        status="active",
                    ),
                    Conversation(
                        id=membership_conversation_id,
                        user_id=student_id,
                        title="Membership-revoked escalation",
                    ),
                    Conversation(
                        id=role_conversation_id,
                        user_id=student_id,
                        title="Role-revoked escalation",
                    ),
                ]
            )
            await setup.flush()
            setup.add_all(
                [
                    Message(
                        id=uuid.uuid4(),
                        conversation_id=membership_conversation_id,
                        user_id=student_id,
                        role="user",
                        content="Private learner message one.",
                    ),
                    Message(
                        id=uuid.uuid4(),
                        conversation_id=role_conversation_id,
                        user_id=student_id,
                        role="user",
                        content="Private learner message two.",
                    ),
                    Escalation(
                        id=membership_case_id,
                        conversation_id=membership_conversation_id,
                        user_id=student_id,
                        reviewer_id=membership_teacher_id,
                        status="open",
                        reason="Membership revocation history.",
                    ),
                    Escalation(
                        id=role_case_id,
                        conversation_id=role_conversation_id,
                        user_id=student_id,
                        reviewer_id=role_teacher_id,
                        status="resolved",
                        reason="Teacher role revocation history.",
                    ),
                ]
            )
            setup.add_all(
                [
                    Notification(
                        id=notification_ids[0],
                        user_id=membership_teacher_id,
                        student_id=student_id,
                        title="New Student Escalation",
                        body="A student requested help.",
                        type="escalation",
                    ),
                    Notification(
                        id=notification_ids[1],
                        user_id=role_teacher_id,
                        student_id=student_id,
                        title="New Student Escalation",
                        body="A student requested help.",
                        type="escalation",
                    ),
                    Notification(
                        id=notification_ids[2],
                        user_id=student_id,
                        title="Teacher Review Available",
                        body="Your teacher responded.",
                        type="escalation",
                    ),
                    Notification(
                        id=notification_ids[3],
                        user_id=admin_id,
                        student_id=student_id,
                        title="Admin escalation notice",
                        body="Administrator review notice.",
                        type="escalation",
                    ),
                ]
            )
            await setup.commit()

        # Both teachers can initially read only their own assigned case.
        for teacher_id, case_id in (
            (membership_teacher_id, membership_case_id),
            (role_teacher_id, role_case_id),
        ):
            async with AsyncSession(engine, expire_on_commit=False) as teacher_session:
                await teacher_session.execute(text("SET LOCAL ROLE gilani_runtime"))
                await set_rls_user_context(teacher_session, teacher_id)
                visible = (
                    await teacher_session.execute(
                        text("SELECT id FROM learning.escalations WHERE id = :case_id"),
                        {"case_id": case_id},
                    )
                ).scalar_one_or_none()
                assert visible == case_id
                notice_visible = (
                    await teacher_session.execute(
                        text(
                            "SELECT id FROM communications.notifications "
                            "WHERE id = :notification_id"
                        ),
                        {
                            "notification_id": (
                                notification_ids[0]
                                if teacher_id == membership_teacher_id
                                else notification_ids[1]
                            )
                        },
                    )
                ).scalar_one_or_none()
                assert notice_visible is not None

        # Revoke and later reactivate the first teacher's school membership.
        async with AsyncSession(engine, expire_on_commit=False) as revoke_session:
            await set_rls_user_context(revoke_session, admin_id)
            await revoke_session.execute(
                text(
                    "UPDATE identity.school_memberships "
                    "SET status = 'revoked', updated_at = now() WHERE id = :id"
                ),
                {"id": membership_ids[0]},
            )
            await revoke_session.commit()

        async with AsyncSession(engine, expire_on_commit=False) as restore_session:
            await set_rls_user_context(restore_session, admin_id)
            await restore_session.execute(
                text(
                    "UPDATE identity.school_memberships "
                    "SET status = 'active', updated_at = now() WHERE id = :id"
                ),
                {"id": membership_ids[0]},
            )
            await restore_session.commit()

        # Revoke and later restore the second teacher's teacher role.
        async with AsyncSession(engine, expire_on_commit=False) as revoke_session:
            await revoke_session.execute(
                text(
                    "UPDATE identity.user_roles SET revoked_at = now(), updated_at = now() "
                    "WHERE user_id = :user_id AND role_key = 'teacher'"
                ),
                {"user_id": role_teacher_id},
            )
            await revoke_session.commit()

        async with AsyncSession(engine, expire_on_commit=False) as restore_session:
            await restore_session.execute(
                text(
                    "UPDATE identity.user_roles SET revoked_at = NULL, updated_at = now() "
                    "WHERE user_id = :user_id AND role_key = 'teacher'"
                ),
                {"user_id": role_teacher_id},
            )
            await restore_session.commit()

        # Restoring authorization prerequisites must not restore old reviewer links.
        for teacher_id, case_id in (
            (membership_teacher_id, membership_case_id),
            (role_teacher_id, role_case_id),
        ):
            async with AsyncSession(engine, expire_on_commit=False) as teacher_session:
                await teacher_session.execute(text("SET LOCAL ROLE gilani_runtime"))
                await set_rls_user_context(teacher_session, teacher_id)
                visible = (
                    await teacher_session.execute(
                        text("SELECT id FROM learning.escalations WHERE id = :case_id"),
                        {"case_id": case_id},
                    )
                ).scalar_one_or_none()
                assert visible is None
                visible_conversation = (
                    await teacher_session.execute(
                        text("SELECT id FROM learning.conversations WHERE id = :conversation_id"),
                        {
                            "conversation_id": (
                                membership_conversation_id
                                if case_id == membership_case_id
                                else role_conversation_id
                            )
                        },
                    )
                ).scalar_one_or_none()
                assert visible_conversation is None
                hidden_notice = (
                    await teacher_session.execute(
                        text(
                            "SELECT id FROM communications.notifications "
                            "WHERE id = :notification_id"
                        ),
                        {
                            "notification_id": (
                                notification_ids[0]
                                if teacher_id == membership_teacher_id
                                else notification_ids[1]
                            )
                        },
                    )
                ).scalar_one_or_none()
                assert hidden_notice is None

        # Student and administrator retain the complete historical records.
        for owner_id in (student_id, admin_id):
            async with AsyncSession(engine, expire_on_commit=False) as retained_session:
                await retained_session.execute(text("SET LOCAL ROLE gilani_runtime"))
                await set_rls_user_context(retained_session, owner_id)
                retained_cases = (
                    await retained_session.execute(
                        text(
                            "SELECT id, reviewer_id FROM learning.escalations "
                            "WHERE id IN (:membership_case, :role_case)"
                        ),
                        {
                            "membership_case": membership_case_id,
                            "role_case": role_case_id,
                        },
                    )
                ).all()
                retained_conversations_result = await retained_session.execute(
                    text(
                        "SELECT id FROM learning.conversations "
                        "WHERE id IN (:membership_conversation, :role_conversation)"
                    ),
                    {
                        "membership_conversation": membership_conversation_id,
                        "role_conversation": role_conversation_id,
                    },
                )
                retained_conversations = retained_conversations_result.scalars().all()
                retained_messages_result = await retained_session.execute(
                    text(
                        "SELECT id FROM learning.messages "
                        "WHERE conversation_id IN "
                        "(:membership_conversation, :role_conversation)"
                    ),
                    {
                        "membership_conversation": membership_conversation_id,
                        "role_conversation": role_conversation_id,
                    },
                )
                retained_messages = retained_messages_result.scalars().all()
                assert {row.id for row in retained_cases} == set(escalation_ids)
                assert all(row.reviewer_id is None for row in retained_cases)
                assert set(retained_conversations) == set(conversation_ids)
                assert len(retained_messages) == 2
                if owner_id == student_id:
                    student_notice = (
                        await retained_session.execute(
                            text(
                                "SELECT id FROM communications.notifications "
                                "WHERE id = :notification_id"
                            ),
                            {"notification_id": notification_ids[2]},
                        )
                    ).scalar_one_or_none()
                    assert student_notice == notification_ids[2]
                else:
                    admin_notice = (
                        await retained_session.execute(
                            text(
                                "SELECT id FROM communications.notifications "
                                "WHERE id = :notification_id"
                            ),
                            {"notification_id": notification_ids[3]},
                        )
                    ).scalar_one_or_none()
                    assert admin_notice == notification_ids[3]

    finally:
        if database_ready:
            async with AsyncSession(engine, expire_on_commit=False) as cleanup:
                await cleanup.execute(
                    text(
                        "DELETE FROM communications.notifications "
                        "WHERE id IN (:n1, :n2, :n3, :n4)"
                    ),
                    {
                        "n1": notification_ids[0],
                        "n2": notification_ids[1],
                        "n3": notification_ids[2],
                        "n4": notification_ids[3],
                    },
                )
                await cleanup.execute(
                    text(
                        """
                        DELETE FROM learning.escalations
                        WHERE id IN (:membership_case, :role_case)
                        """
                    ),
                    {
                        "membership_case": membership_case_id,
                        "role_case": role_case_id,
                    },
                )
                await cleanup.execute(
                    text(
                        "DELETE FROM learning.messages WHERE conversation_id IN "
                        "(:membership_conversation, :role_conversation)"
                    ),
                    {
                        "membership_conversation": membership_conversation_id,
                        "role_conversation": role_conversation_id,
                    },
                )
                await cleanup.execute(
                    text(
                        "DELETE FROM learning.conversations WHERE id IN "
                        "(:membership_conversation, :role_conversation)"
                    ),
                    {
                        "membership_conversation": membership_conversation_id,
                        "role_conversation": role_conversation_id,
                    },
                )
                await cleanup.execute(
                    text(
                        "DELETE FROM identity.school_memberships "
                        "WHERE id IN (:membership_teacher, :role_teacher, :student)"
                    ),
                    {
                        "membership_teacher": membership_ids[0],
                        "role_teacher": membership_ids[1],
                        "student": membership_ids[2],
                    },
                )
                await cleanup.execute(
                    text(
                        "DELETE FROM identity.teacher_profiles WHERE user_id IN "
                        "(:membership_teacher, :role_teacher)"
                    ),
                    {
                        "membership_teacher": membership_teacher_id,
                        "role_teacher": role_teacher_id,
                    },
                )
                await cleanup.execute(
                    text(
                        "DELETE FROM identity.user_roles "
                        "WHERE user_id IN (:membership_teacher, :role_teacher, :student, :admin)"
                    ),
                    {
                        "membership_teacher": membership_teacher_id,
                        "role_teacher": role_teacher_id,
                        "student": student_id,
                        "admin": admin_id,
                    },
                )
                await cleanup.execute(
                    text("DELETE FROM identity.schools WHERE id = :id"),
                    {"id": school_id},
                )
                await cleanup.execute(
                    text(
                        "DELETE FROM identity.users "
                        "WHERE id IN (:membership_teacher, :role_teacher, :student, :admin)"
                    ),
                    {
                        "membership_teacher": membership_teacher_id,
                        "role_teacher": role_teacher_id,
                        "student": student_id,
                        "admin": admin_id,
                    },
                )
                await cleanup.commit()
            await engine.dispose()
