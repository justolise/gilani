"""Verify transaction-local RLS identity never leaks across pooled connections."""

from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from api.db.models.identity import User, UserProfile
from api.db.session import set_rls_user_context


def _integration_database_url() -> str | None:
    url = os.getenv("INTEGRATION_DATABASE_URL")
    if not url:
        return None
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
    return url


@pytest.mark.asyncio
async def test_rls_user_context_does_not_leak_between_pooled_connection_borrowers() -> None:
    database_url = _integration_database_url()
    if not database_url:
        pytest.skip("INTEGRATION_DATABASE_URL is not configured.")

    # A one-connection pool guarantees each short-lived session borrows the same
    # PostgreSQL backend, making identity leakage observable and deterministic.
    engine = create_async_engine(
        database_url,
        pool_pre_ping=True,
        pool_size=1,
        max_overflow=0,
    )
    user_a = uuid.uuid4()
    user_b = uuid.uuid4()

    try:
        async with engine.connect() as connection:
            can_set_runtime_role = await connection.scalar(
                text("SELECT pg_has_role(current_user, 'gilani_runtime', 'SET')")
            )
            if not can_set_runtime_role:
                pytest.skip(
                    "The integration database role cannot SET ROLE gilani_runtime."
                )

        async with AsyncSession(engine, expire_on_commit=False) as setup_session:
            setup_session.add_all(
                [
                    User(id=user_a, email=f"{user_a}@rls-pool.test", status="active"),
                    User(id=user_b, email=f"{user_b}@rls-pool.test", status="active"),
                    UserProfile(user_id=user_a, display_name="Pooled User A"),
                    UserProfile(user_id=user_b, display_name="Pooled User B"),
                ]
            )
            await setup_session.commit()

        async def read_profiles_as(
            user_id: uuid.UUID | None,
        ) -> tuple[int, set[uuid.UUID]]:
            async with AsyncSession(engine, expire_on_commit=False) as session:
                await session.execute(text("SET LOCAL ROLE gilani_runtime"))
                backend_pid = await session.scalar(text("SELECT pg_backend_pid()"))
                if user_id is not None:
                    await set_rls_user_context(session, user_id)
                result = await session.execute(
                    select(UserProfile).where(UserProfile.user_id.in_([user_a, user_b]))
                )
                return int(backend_pid), {profile.user_id for profile in result.scalars().all()}

        pid_a, visible_a = await read_profiles_as(user_a)
        pid_without_identity, visible_without_identity = await read_profiles_as(None)
        pid_b, visible_b = await read_profiles_as(user_b)

        assert pid_a == pid_without_identity == pid_b
        assert visible_a == {user_a}
        assert visible_without_identity == set()
        assert visible_b == {user_b}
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
        await engine.dispose()
