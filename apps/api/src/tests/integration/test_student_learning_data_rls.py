from __future__ import annotations

import os
import uuid
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm.exc import StaleDataError

from api.db.models.identity import User, UserProfile, UserRole
from api.db.models.learning import (
    Conversation,
    Message,
    MessageFeedback,
    Quiz,
    QuizAttempt,
    StudyPlan,
    StudyPlanItem,
)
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
async def test_student_learning_records_are_scoped_to_owned_parents() -> None:
    db_url = _live_database_url()
    if not db_url:
        pytest.skip("No INTEGRATION_DATABASE_URL configured; skipping student learning RLS test.")

    engine = create_async_engine(db_url, pool_pre_ping=True)
    student_id = uuid.uuid4()
    other_student_id = uuid.uuid4()
    suspended_user_id = uuid.uuid4()
    own_conversation_id = uuid.uuid4()
    other_conversation_id = uuid.uuid4()
    suspended_conversation_id = uuid.uuid4()
    own_quiz_id = uuid.uuid4()
    other_quiz_id = uuid.uuid4()
    own_plan_id = uuid.uuid4()
    other_plan_id = uuid.uuid4()
    own_user_message_id = uuid.uuid4()
    own_assistant_message_id = uuid.uuid4()
    other_assistant_message_id = uuid.uuid4()
    now = datetime.now(UTC)
    database_ready = False

    try:
        try:
            async with engine.connect() as connection:
                can_set_runtime_role = (
                    await connection.execute(
                        text("SELECT pg_has_role(current_user, 'gilani_runtime', 'SET')")
                    )
                ).scalar_one()
                if not can_set_runtime_role:
                    pytest.skip(
                        "Connected database role cannot SET ROLE gilani_runtime; "
                        "student learning RLS test requires an appropriately configured test role."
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
                        id=student_id,
                        email=f"{student_id}@learning-rls.local",
                        status="active",
                        email_verified_at=now,
                    ),
                    User(
                        id=other_student_id,
                        email=f"{other_student_id}@learning-rls.local",
                        status="active",
                        email_verified_at=now,
                    ),
                    User(
                        id=suspended_user_id,
                        email=f"{suspended_user_id}@learning-rls.local",
                        status="active",
                        email_verified_at=now,
                    ),
                ]
            )
            await setup.flush()
            setup.add_all(
                [
                    UserRole(id=uuid.uuid4(), user_id=student_id, role_key="student"),
                    UserRole(id=uuid.uuid4(), user_id=other_student_id, role_key="student"),
                    UserRole(id=uuid.uuid4(), user_id=suspended_user_id, role_key="student"),
                    UserProfile(user_id=suspended_user_id, display_name="Suspended learner"),
                    Conversation(
                        id=own_conversation_id,
                        user_id=student_id,
                        title="Own conversation",
                        created_at=now,
                        updated_at=now,
                    ),
                    Conversation(
                        id=other_conversation_id,
                        user_id=other_student_id,
                        title="Other conversation",
                        created_at=now,
                        updated_at=now,
                    ),
                    Conversation(
                        id=suspended_conversation_id,
                        user_id=suspended_user_id,
                        title="Suspended learner conversation",
                        created_at=now,
                        updated_at=now,
                    ),
                    Message(
                        id=other_assistant_message_id,
                        conversation_id=other_conversation_id,
                        user_id=other_student_id,
                        role="assistant",
                        content="Other learner's tutor response",
                        status="complete",
                        usage={"provider": "test"},
                        created_at=now,
                        updated_at=now,
                    ),
                    Quiz(
                        id=own_quiz_id,
                        user_id=student_id,
                        topic="Own quiz",
                        difficulty="mixed",
                        questions=[],
                        created_at=now,
                        updated_at=now,
                    ),
                    Quiz(
                        id=other_quiz_id,
                        user_id=other_student_id,
                        topic="Other quiz",
                        difficulty="mixed",
                        questions=[],
                        created_at=now,
                        updated_at=now,
                    ),
                    StudyPlan(
                        id=own_plan_id,
                        user_id=student_id,
                        goal="Own study plan",
                        created_at=now,
                        updated_at=now,
                    ),
                    StudyPlan(
                        id=other_plan_id,
                        user_id=other_student_id,
                        goal="Other study plan",
                        created_at=now,
                        updated_at=now,
                    ),
                ]
            )
            await setup.commit()

            # Deactivation revokes issued sessions, and reactivation must not
            # erase the cutoff or make previously-issued tokens valid again.
            await setup.execute(
                update(User)
                .where(User.id == suspended_user_id)
                .values(status="suspended")
            )
            await setup.commit()
            revoked_at = (
                await setup.execute(
                    select(User.tokens_valid_after).where(User.id == suspended_user_id)
                )
            ).scalar_one()
            assert revoked_at is not None

            await setup.execute(
                update(User)
                .where(User.id == suspended_user_id)
                .values(status="active")
            )
            await setup.commit()
            retained_cutoff = (
                await setup.execute(
                    select(User.tokens_valid_after).where(User.id == suspended_user_id)
                )
            ).scalar_one()
            assert retained_cutoff == revoked_at

            await setup.execute(
                update(User)
                .where(User.id == suspended_user_id)
                .values(status="suspended")
            )
            await setup.commit()

        # A suspended account cannot use stale app.user_id context to read
        # owner-scoped identity or learning rows through PostgreSQL RLS.
        async with AsyncSession(engine, expire_on_commit=False) as suspended_session:
            await suspended_session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(suspended_session, suspended_user_id)
            current_user_id = (
                await suspended_session.execute(text("SELECT app.current_user_id()"))
            ).scalar_one()
            assert current_user_id is None
            profile = (
                await suspended_session.execute(
                    select(UserProfile).where(UserProfile.user_id == suspended_user_id)
                )
            ).scalar_one_or_none()
            conversation = (
                await suspended_session.execute(
                    select(Conversation).where(Conversation.id == suspended_conversation_id)
                )
            ).scalar_one_or_none()
            assert profile is None
            assert conversation is None

        # A learner can create a normal user message in their own conversation.
        async with AsyncSession(engine, expire_on_commit=False) as session:
            await session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(session, student_id)
            session.add(
                Message(
                    id=own_user_message_id,
                    conversation_id=own_conversation_id,
                    user_id=student_id,
                    role="user",
                    content="Please explain fractions.",
                    status="complete",
                    usage=None,
                    created_at=now,
                    updated_at=now,
                )
            )
            await session.commit()

        # A learner cannot forge an assistant response without the trusted chat context.
        async with AsyncSession(engine, expire_on_commit=False) as session:
            await session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(session, student_id)
            session.add(
                Message(
                    id=own_assistant_message_id,
                    conversation_id=own_conversation_id,
                    user_id=student_id,
                    role="assistant",
                    content="Forged tutor response",
                    status="complete",
                    usage={"provider": "forged"},
                    created_at=now,
                    updated_at=now,
                )
            )
            with pytest.raises(DBAPIError):
                await session.flush()
            await session.rollback()

        # The chat server can create its own assistant row in the same owned thread.
        async with AsyncSession(engine, expire_on_commit=False) as session:
            await session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(session, student_id)
            await set_rls_service_context(session, "chat_completion")
            session.add(
                Message(
                    id=own_assistant_message_id,
                    conversation_id=own_conversation_id,
                    user_id=student_id,
                    role="assistant",
                    content="Server-generated tutor response",
                    status="complete",
                    usage={"provider": "test"},
                    created_at=now,
                    updated_at=now,
                )
            )
            await session.commit()

        # Assistant state changes also require the trusted chat context.
        async with AsyncSession(engine, expire_on_commit=False) as session:
            await session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(session, student_id)
            assistant_message = (
                await session.execute(select(Message).where(Message.id == own_assistant_message_id))
            ).scalar_one()
            assistant_message.content = "Attempted client-side rewrite"
            with pytest.raises((DBAPIError, StaleDataError)):
                await session.flush()
            await session.rollback()

        async with AsyncSession(engine, expire_on_commit=False) as session:
            await session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(session, student_id)
            await set_rls_service_context(session, "chat_completion")
            assistant_message = (
                await session.execute(select(Message).where(Message.id == own_assistant_message_id))
            ).scalar_one()
            assistant_message.content = "Updated by chat workflow"
            await session.commit()

        # Feedback is allowed only for an assistant message in the learner's own thread.
        async with AsyncSession(engine, expire_on_commit=False) as session:
            await session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(session, student_id)
            session.add(
                MessageFeedback(
                    id=uuid.uuid4(),
                    message_id=own_assistant_message_id,
                    user_id=student_id,
                    rating=1,
                    comment="Helpful explanation",
                    created_at=now,
                    updated_at=now,
                )
            )
            await session.commit()

        async with AsyncSession(engine, expire_on_commit=False) as session:
            await session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(session, student_id)
            session.add(
                MessageFeedback(
                    id=uuid.uuid4(),
                    message_id=own_user_message_id,
                    user_id=student_id,
                    rating=1,
                    comment="Invalid feedback target",
                    created_at=now,
                    updated_at=now,
                )
            )
            with pytest.raises(DBAPIError):
                await session.flush()
            await session.rollback()

        async with AsyncSession(engine, expire_on_commit=False) as session:
            await session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(session, student_id)
            session.add(
                MessageFeedback(
                    id=uuid.uuid4(),
                    message_id=other_assistant_message_id,
                    user_id=student_id,
                    rating=1,
                    comment="Cross-user feedback",
                    created_at=now,
                    updated_at=now,
                )
            )
            with pytest.raises(DBAPIError):
                await session.flush()
            await session.rollback()

        # A user_id owned by the caller cannot be attached to another user's conversation.
        async with AsyncSession(engine, expire_on_commit=False) as session:
            await session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(session, student_id)
            session.add(
                Message(
                    id=uuid.uuid4(),
                    conversation_id=other_conversation_id,
                    user_id=student_id,
                    role="user",
                    content="Cross-thread insert",
                    status="complete",
                    created_at=now,
                    updated_at=now,
                )
            )
            with pytest.raises(DBAPIError):
                await session.flush()
            await session.rollback()

        # Quiz attempts must reference a quiz owned by the same learner.
        async with AsyncSession(engine, expire_on_commit=False) as session:
            await session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(session, student_id)
            session.add(
                QuizAttempt(
                    id=uuid.uuid4(),
                    quiz_id=own_quiz_id,
                    user_id=student_id,
                    answers={},
                    score=0,
                    total=0,
                    created_at=now,
                    updated_at=now,
                )
            )
            await session.commit()

        async with AsyncSession(engine, expire_on_commit=False) as session:
            await session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(session, student_id)
            session.add(
                QuizAttempt(
                    id=uuid.uuid4(),
                    quiz_id=other_quiz_id,
                    user_id=student_id,
                    answers={},
                    score=0,
                    total=0,
                    created_at=now,
                    updated_at=now,
                )
            )
            with pytest.raises(DBAPIError):
                await session.flush()
            await session.rollback()

        # Study-plan items must reference a plan owned by the same learner.
        async with AsyncSession(engine, expire_on_commit=False) as session:
            await session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(session, student_id)
            session.add(
                StudyPlanItem(
                    id=uuid.uuid4(),
                    study_plan_id=own_plan_id,
                    user_id=student_id,
                    scheduled_date=date.today(),
                    subject="Mathematics",
                    topic="Fractions",
                    duration_minutes=30,
                    completed=False,
                    created_at=now,
                    updated_at=now,
                )
            )
            await session.commit()

        async with AsyncSession(engine, expire_on_commit=False) as session:
            await session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(session, student_id)
            session.add(
                StudyPlanItem(
                    id=uuid.uuid4(),
                    study_plan_id=other_plan_id,
                    user_id=student_id,
                    scheduled_date=date.today(),
                    subject="Mathematics",
                    topic="Foreign plan task",
                    duration_minutes=30,
                    completed=False,
                    created_at=now,
                    updated_at=now,
                )
            )
            with pytest.raises(DBAPIError):
                await session.flush()
            await session.rollback()

    finally:
        try:
            if database_ready:
                async with engine.begin() as cleanup:
                    await cleanup.execute(
                        text(
                            "DELETE FROM identity.users "
                            "WHERE id IN (:student_id, :other_student_id, :suspended_user_id)"
                        ),
                        {
                            "student_id": student_id,
                            "other_student_id": other_student_id,
                            "suspended_user_id": suspended_user_id,
                        },
                    )
        finally:
            await engine.dispose()
