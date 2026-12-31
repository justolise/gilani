"""
Integration test verifying portable PostgreSQL RLS isolation.

Skipped automatically when no live PostgreSQL database is reachable
(e.g. unit-only CI runs). When run against a migrated PostgreSQL instance,
it inserts two users' profiles, switches to `gilani_runtime`, and asserts
that setting `app.user_id` to User A prevents reading or modifying User B's rows.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from api.db.models.ai_billing import AIUsageEvent
from api.db.models.communications import Notification, RevisionReminderDelivery
from api.db.models.identity import GuardianConsent, User, UserProfile, UserRole, UserSettings
from api.db.models.learning import RevisionSchedule
from api.db.session import set_rls_service_context, set_rls_user_context

pytestmark = pytest.mark.integration


def _live_database_url() -> str | None:
    """Return an explicitly configured asyncpg integration-test database URL."""
    url = os.getenv("INTEGRATION_DATABASE_URL")

    if not url:
        return None

    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+asyncpg://", 1)

    return url


@pytest.mark.asyncio
async def test_rls_isolates_user_profiles_across_users() -> None:
    db_url = _live_database_url()
    if not db_url:
        pytest.skip("No INTEGRATION_DATABASE_URL configured; skipping live RLS integration test.")

    engine = create_async_engine(db_url, pool_pre_ping=True)
    user_a = uuid.uuid4()
    user_b = uuid.uuid4()

    try:
        try:
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
                can_set_runtime_role = (
                    await conn.execute(
                        text("""
                            SELECT pg_has_role(
                                current_user,
                                'gilani_runtime',
                                'SET'
                            )
                        """)
                    )
                ).scalar_one()

                if not can_set_runtime_role:
                    pytest.skip(
                        "Connected database role cannot SET ROLE gilani_runtime; "
                        "RLS integration test requires an appropriately configured test role."
                    )
        except pytest.skip.Exception:
            raise
        except Exception as exc:
            pytest.skip(f"PostgreSQL not reachable: {exc}")

        # Seed two users + profiles as migration/admin connection, then clean up after.
        async with AsyncSession(engine, expire_on_commit=False) as setup_session:
            setup_session.add_all(
                [
                    User(id=user_a, email=f"{user_a}@test.local", status="active"),
                    User(id=user_b, email=f"{user_b}@test.local", status="active"),
                    UserProfile(user_id=user_a, display_name="Alice RLS"),
                    UserProfile(user_id=user_b, display_name="Bob RLS"),
                ]
            )
            await setup_session.commit()

        try:
            # Verify RLS enforcement as least-privilege gilani_runtime role
            async with AsyncSession(engine, expire_on_commit=False) as rls_session:
                await rls_session.execute(text("SET LOCAL ROLE gilani_runtime"))
                await set_rls_user_context(rls_session, user_a)

                rows = (
                    (
                        await rls_session.execute(
                            select(UserProfile).where(UserProfile.user_id.in_([user_a, user_b]))
                        )
                    )
                    .scalars()
                    .all()
                )

                assert len(rows) == 1
                assert rows[0].user_id == user_a
                assert rows[0].display_name == "Alice RLS"
        finally:
            async with AsyncSession(engine, expire_on_commit=False) as cleanup_session:
                await cleanup_session.execute(
                    text("DELETE FROM identity.user_profiles WHERE user_id IN (:a, :b)"),
                    {"a": user_a, "b": user_b},
                )
                await cleanup_session.execute(
                    text("DELETE FROM identity.users WHERE id IN (:a, :b)"),
                    {"a": user_a, "b": user_b},
                )
                await cleanup_session.commit()
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_guardian_consent_confirmation_is_scoped_and_single_use() -> None:
    """A caller-set GUC must not bypass consent RLS; only the narrow function may confirm."""
    db_url = _live_database_url()
    if not db_url:
        pytest.skip("No INTEGRATION_DATABASE_URL configured; skipping live RLS integration test.")

    engine = create_async_engine(db_url, pool_pre_ping=True)
    child_a = uuid.uuid4()
    child_b = uuid.uuid4()
    token_a = "guardian-consent-token-a-for-integration"
    token_b = "guardian-consent-token-b-for-integration"
    token_hash_a = hashlib.sha256(token_a.encode()).hexdigest()
    token_hash_b = hashlib.sha256(token_b.encode()).hexdigest()
    seeded = False

    try:
        try:
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
                can_set_runtime_role = (
                    await conn.execute(
                        text("SELECT pg_has_role(current_user, 'gilani_runtime', 'SET')")
                    )
                ).scalar_one()
                if not can_set_runtime_role:
                    pytest.skip(
                        "Connected database role cannot SET ROLE gilani_runtime; "
                        "guardian-consent integration test requires the runtime role."
                    )
        except pytest.skip.Exception:
            raise
        except Exception as exc:
            pytest.skip(f"PostgreSQL not reachable: {exc}")

        async with AsyncSession(engine, expire_on_commit=False) as setup_session:
            setup_session.add_all(
                [
                    User(id=child_a, email=f"{child_a}@test.local", status="active"),
                    User(id=child_b, email=f"{child_b}@test.local", status="active"),
                ]
            )
            await setup_session.flush()
            setup_session.add_all(
                [
                    GuardianConsent(
                        id=uuid.uuid4(),
                        child_user_id=child_a,
                        guardian_email="guardian-a@example.test",
                        token_hash=token_hash_a,
                        status="pending",
                        policy_version="integration-test",
                        expires_at=datetime.now(UTC) + timedelta(hours=1),
                    ),
                    GuardianConsent(
                        id=uuid.uuid4(),
                        child_user_id=child_b,
                        guardian_email="guardian-b@example.test",
                        token_hash=token_hash_b,
                        status="pending",
                        policy_version="integration-test",
                        expires_at=datetime.now(UTC) + timedelta(hours=1),
                    ),
                ]
            )
            await setup_session.commit()
            seeded = True

        # Even a runtime caller that sets the old privileged GUC cannot read
        # another learner's consent rows directly.
        async with AsyncSession(engine, expire_on_commit=False) as runtime_session:
            await runtime_session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await runtime_session.execute(
                text("SELECT set_config('app.service_context', 'guardian_consent', true)")
            )
            visible_rows = (
                await runtime_session.execute(
                    text(
                        "SELECT child_user_id FROM identity.guardian_consents "
                        "WHERE child_user_id IN (:child_a, :child_b)"
                    ),
                    {"child_a": child_a, "child_b": child_b},
                )
            ).all()
            assert visible_rows == []

            confirmed = await runtime_session.execute(
                text(
                    """
                    SELECT *
                    FROM identity.confirm_guardian_consent(
                        :token_hash,
                        :guardian_name,
                        :relationship,
                        :accepted
                    )
                    """
                ),
                {
                    "token_hash": token_hash_a,
                    "guardian_name": "Integration Guardian",
                    "relationship": "parent",
                    "accepted": True,
                },
            )
            row = confirmed.mappings().one()
            assert row["out_child_user_id"] == child_a
            assert row["out_consent_status"] == "approved"
            assert row["out_policy_version"] == "integration-test"
            assert row["out_decision_recorded"] is True
            await runtime_session.commit()

        # A second call with the same token cannot record another decision.
        async with AsyncSession(engine, expire_on_commit=False) as runtime_session:
            await runtime_session.execute(text("SET LOCAL ROLE gilani_runtime"))
            reused = await runtime_session.execute(
                text(
                    """
                    SELECT *
                    FROM identity.confirm_guardian_consent(
                        :token_hash,
                        :guardian_name,
                        :relationship,
                        :accepted
                    )
                    """
                ),
                {
                    "token_hash": token_hash_a,
                    "guardian_name": "Another Guardian",
                    "relationship": "legal_guardian",
                    "accepted": False,
                },
            )
            reused_row = reused.mappings().one()
            assert reused_row["out_consent_status"] == "approved"
            assert reused_row["out_decision_recorded"] is False
            await runtime_session.commit()

        async def confirm_same_token(accepted: bool) -> dict[str, object]:
            async with AsyncSession(engine, expire_on_commit=False) as runtime_session:
                await runtime_session.execute(text("SET LOCAL ROLE gilani_runtime"))
                result = await runtime_session.execute(
                    text(
                        """
                        SELECT *
                        FROM identity.confirm_guardian_consent(
                            :token_hash,
                            :guardian_name,
                            :relationship,
                            :accepted
                        )
                        """
                    ),
                    {
                        "token_hash": token_hash_b,
                        "guardian_name": "Concurrent Guardian",
                        "relationship": "parent",
                        "accepted": accepted,
                    },
                )
                row = dict(result.mappings().one())
                # Keep the row lock until the competing confirmation is waiting.
                await asyncio.sleep(0.15)
                await runtime_session.commit()
                return row

        concurrent_results = await asyncio.gather(
            confirm_same_token(True),
            confirm_same_token(False),
        )
        assert sum(bool(row["out_decision_recorded"]) for row in concurrent_results) == 1
        final_statuses = {row["out_consent_status"] for row in concurrent_results}
        assert len(final_statuses) == 1
        assert final_statuses.pop() in {"approved", "declined"}
    finally:
        if seeded:
            async with AsyncSession(engine, expire_on_commit=False) as cleanup_session:
                await cleanup_session.execute(
                    text("DELETE FROM identity.users WHERE id IN (:child_a, :child_b)"),
                    {"child_a": child_a, "child_b": child_b},
                )
                await cleanup_session.commit()
        await engine.dispose()


@pytest.mark.asyncio
async def test_rls_allows_only_admin_and_cron_scoped_cross_user_reads() -> None:
    db_url = _live_database_url()
    if not db_url:
        pytest.skip("No INTEGRATION_DATABASE_URL configured; skipping live RLS integration test.")

    engine = create_async_engine(db_url, pool_pre_ping=True)
    admin_id = uuid.uuid4()
    learner_a = uuid.uuid4()
    learner_b = uuid.uuid4()

    try:
        try:
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
                can_set_runtime_role = (
                    await conn.execute(
                        text(
                            """
                            SELECT pg_has_role(
                                current_user,
                                'gilani_runtime',
                                'SET'
                            )
                            """
                        )
                    )
                ).scalar_one()
                if not can_set_runtime_role:
                    pytest.skip(
                        "Connected database role cannot SET ROLE gilani_runtime; "
                        "RLS integration test requires an appropriately configured test role."
                    )
        except pytest.skip.Exception:
            raise
        except Exception as exc:
            pytest.skip(f"PostgreSQL not reachable: {exc}")

        async with AsyncSession(engine, expire_on_commit=False) as setup_session:
            setup_session.add_all(
                [
                    User(id=admin_id, email=f"{admin_id}@test.local", status="active"),
                    User(id=learner_a, email=f"{learner_a}@test.local", status="active"),
                    User(id=learner_b, email=f"{learner_b}@test.local", status="active"),
                    UserProfile(user_id=admin_id, display_name="Admin RLS"),
                    UserProfile(user_id=learner_a, display_name="Learner A"),
                    UserProfile(user_id=learner_b, display_name="Learner B"),
                    UserSettings(
                        user_id=learner_a,
                        custom_preferences={"notificationsDigest": True},
                    ),
                    UserSettings(
                        user_id=learner_b,
                        custom_preferences={"notificationsDigest": True},
                    ),
                    RevisionSchedule(
                        id=uuid.uuid4(),
                        user_id=learner_a,
                        topic="Algebra",
                        topic_key="algebra",
                        last_accuracy=0.7,
                        last_reviewed_at=datetime.now(UTC),
                        next_review_at=datetime.now(UTC),
                    ),
                    UserRole(id=uuid.uuid4(), user_id=admin_id, role_key="admin"),
                ]
            )
            await setup_session.commit()

        try:
            async with AsyncSession(engine, expire_on_commit=False) as admin_session:
                await admin_session.execute(text("SET LOCAL ROLE gilani_runtime"))
                await set_rls_user_context(admin_session, admin_id)
                admin_rows = (
                    (
                        await admin_session.execute(
                            select(UserProfile).where(UserProfile.user_id == learner_a)
                        )
                    )
                    .scalars()
                    .all()
                )
                assert len(admin_rows) == 1
                assert admin_rows[0].display_name == "Learner A"
                admin_settings = (
                    (
                        await admin_session.execute(
                            select(UserSettings).where(UserSettings.user_id == learner_a)
                        )
                    )
                    .scalars()
                    .all()
                )
                assert len(admin_settings) == 1

            async with AsyncSession(engine, expire_on_commit=False) as digest_session:
                await digest_session.execute(text("SET LOCAL ROLE gilani_runtime"))
                await set_rls_service_context(digest_session, "weekly_digest")
                digest_rows = (
                    (
                        await digest_session.execute(
                            select(UserProfile).where(
                                UserProfile.user_id.in_([learner_a, learner_b])
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                digest_settings = (
                    (
                        await digest_session.execute(
                            select(UserSettings).where(
                                UserSettings.user_id.in_([learner_a, learner_b])
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                assert {row.user_id for row in digest_rows} == {learner_a, learner_b}
                assert {row.user_id for row in digest_settings} == {learner_a, learner_b}

            async with AsyncSession(engine, expire_on_commit=False) as reminder_session:
                await reminder_session.execute(text("SET LOCAL ROLE gilani_runtime"))
                await set_rls_service_context(reminder_session, "revision_reminders")
                schedule_rows = (
                    (
                        await reminder_session.execute(
                            select(RevisionSchedule).where(RevisionSchedule.user_id == learner_a)
                        )
                    )
                    .scalars()
                    .all()
                )
                assert len(schedule_rows) == 1
                worker_settings = (
                    await reminder_session.execute(
                        select(UserSettings).where(UserSettings.user_id == learner_a)
                    )
                ).scalar_one()
                worker_settings.custom_preferences = {
                    **worker_settings.custom_preferences,
                    "revisionWorkerTouched": True,
                }

                reminder_session.add(
                    Notification(
                        id=uuid.uuid4(),
                        user_id=learner_a,
                        title="Time to revise",
                        body="Review Algebra.",
                        type="revision_reminder",
                        link="/quizzes",
                        read=False,
                    )
                )
                reminder_session.add(
                    RevisionReminderDelivery(
                        id=uuid.uuid4(),
                        schedule_id=schedule_rows[0].id,
                        user_id=learner_a,
                        scheduled_for=schedule_rows[0].next_review_at,
                        push_status="skipped",
                        push_attempts=0,
                    )
                )
                await reminder_session.commit()
        finally:
            async with AsyncSession(engine, expire_on_commit=False) as cleanup_session:
                await cleanup_session.execute(
                    text("DELETE FROM identity.user_roles WHERE user_id = :admin_id"),
                    {"admin_id": admin_id},
                )
                await cleanup_session.execute(
                    text(
                        "DELETE FROM identity.user_profiles "
                        "WHERE user_id IN (:admin_id, :learner_a, :learner_b)"
                    ),
                    {
                        "admin_id": admin_id,
                        "learner_a": learner_a,
                        "learner_b": learner_b,
                    },
                )
                delete_users_statement = (
                    "DELETE FROM identity.users WHERE id IN (:admin_id, :learner_a, :learner_b)"
                )
                await cleanup_session.execute(
                    text(delete_users_statement),
                    {
                        "admin_id": admin_id,
                        "learner_a": learner_a,
                        "learner_b": learner_b,
                    },
                )
                await cleanup_session.commit()
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_platform_ai_usage_requires_worker_context_and_is_admin_only() -> None:
    db_url = _live_database_url()
    if not db_url:
        pytest.skip("No INTEGRATION_DATABASE_URL configured; skipping live RLS integration test.")

    engine = create_async_engine(db_url, pool_pre_ping=True)
    admin_id = uuid.uuid4()
    learner_id = uuid.uuid4()
    event_id = uuid.uuid4()
    operation_id = uuid.uuid4()

    try:
        async with AsyncSession(engine, expire_on_commit=False) as setup_session:
            setup_session.add_all(
                [
                    User(id=admin_id, email=f"{admin_id}@test.local", status="active"),
                    User(id=learner_id, email=f"{learner_id}@test.local", status="active"),
                    UserRole(id=uuid.uuid4(), user_id=admin_id, role_key="admin"),
                ]
            )
            await setup_session.commit()

        async with AsyncSession(engine, expire_on_commit=False) as worker_session:
            await worker_session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_service_context(worker_session, "curriculum_ingestion")
            worker_session.add(
                AIUsageEvent(
                    id=event_id,
                    operation_id=operation_id,
                    provider_call_index=0,
                    user_id=None,
                    billing_scope="platform",
                    task_type="global_resource_embedding",
                    provider_key="gemini",
                    model_key="gemini-embedding-001",
                    status="completed",
                    usage_source="unknown",
                    input_tokens=0,
                    output_tokens=0,
                    cached_input_tokens=0,
                    cache_write_input_tokens=0,
                    reasoning_tokens=0,
                    total_tokens=0,
                    modality_usage={},
                    provider_usage={},
                    provider_cost_usd=None,
                    quoted_customer_charge_credits=None,
                    price_version_id=None,
                    created_at=datetime.now(UTC),
                )
            )
            await worker_session.commit()

        async with AsyncSession(engine, expire_on_commit=False) as learner_session:
            await learner_session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(learner_session, learner_id)
            learner_event = await learner_session.get(AIUsageEvent, event_id)
            assert learner_event is None

        async with AsyncSession(engine, expire_on_commit=False) as admin_session:
            await admin_session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(admin_session, admin_id)
            admin_event = await admin_session.get(AIUsageEvent, event_id)
            assert admin_event is not None
            assert admin_event.billing_scope == "platform"

        async with AsyncSession(engine, expire_on_commit=False) as unauthorized_session:
            await unauthorized_session.execute(text("SET LOCAL ROLE gilani_runtime"))
            await set_rls_user_context(unauthorized_session, admin_id)
            unauthorized_session.add(
                AIUsageEvent(
                    id=uuid.uuid4(),
                    operation_id=uuid.uuid4(),
                    provider_call_index=0,
                    user_id=None,
                    billing_scope="platform",
                    task_type="forged_platform_usage",
                    provider_key="gemini",
                    model_key="gemini-embedding-001",
                    status="completed",
                    usage_source="unknown",
                    created_at=datetime.now(UTC),
                )
            )
            with pytest.raises(DBAPIError):
                await unauthorized_session.commit()
            await unauthorized_session.rollback()
    finally:
        async with AsyncSession(engine, expire_on_commit=False) as cleanup_session:
            await cleanup_session.execute(
                text("DELETE FROM identity.user_roles WHERE user_id = :admin_id"),
                {"admin_id": admin_id},
            )
            await cleanup_session.execute(
                text("DELETE FROM identity.users WHERE id IN (:admin_id, :learner_id)"),
                {"admin_id": admin_id, "learner_id": learner_id},
            )
            await cleanup_session.commit()
        await engine.dispose()
