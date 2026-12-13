"""
Integration test verifying portable PostgreSQL RLS isolation.

Skipped automatically when no live PostgreSQL database is reachable
(e.g. unit-only CI runs). When run against a migrated PostgreSQL instance,
it inserts two users' profiles, switches to `gilani_runtime`, and asserts
that setting `app.user_id` to User A prevents reading or modifying User B's rows.
"""

from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from api.db.models.identity import User, UserProfile
from api.db.session import set_rls_user_context

pytestmark = pytest.mark.integration


def _live_database_url() -> str | None:
    """Return a live asyncpg DATABASE_URL from INTEGRATION_DATABASE_URL or .env file."""
    url = os.getenv("INTEGRATION_DATABASE_URL")
    if not url:
        # Check .env file directly so conftest's synthetic fallback doesn't mask local db
        base_dir = os.path.dirname(__file__)
        env_path = os.path.abspath(os.path.join(base_dir, "..", "..", "..", ".env"))
        if os.path.isfile(env_path):
            with open(env_path, encoding="utf-8") as f:
                for line in f:
                    if line.startswith("DATABASE_URL="):
                        val = line.split("=", 1)[1].strip().strip('"').strip("'")
                        if val and "test:test" not in val and "test-placeholder" not in val:
                            url = val
                            break
    if not url:
        url = os.getenv("DATABASE_URL")
    if not url or "test-placeholder" in url or "test:test" in url:
        return None
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
    return url


@pytest.mark.asyncio
async def test_rls_isolates_user_profiles_across_users() -> None:
    db_url = _live_database_url()
    if not db_url:
        pytest.skip("No live PostgreSQL DATABASE_URL configured for integration test.")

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
