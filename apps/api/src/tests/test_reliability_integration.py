"""Real PostgreSQL/Redis reliability checks run in the CI integration job.

These tests are skipped during the fast unit-test job. The dedicated CI job
provides isolated PostgreSQL and Redis service containers.
"""

from __future__ import annotations

import asyncio
import os
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from redis.asyncio import Redis


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_RELIABILITY_INTEGRATION") != "1",
    reason="requires the PostgreSQL and Redis CI service containers",
)


@pytest.mark.asyncio
async def test_redis_nx_claim_is_atomic_and_shared() -> None:
    redis = redis.asyncio.Redis.from_url(os.environ["REDIS_URL"])
    key = f"gilani:reliability-test:{uuid.uuid4()}"
    try:
        assert await redis.ping()
        first_claim = await redis.set(key, "worker-a", nx=True, ex=30)
        second_claim = await redis.set(key, "worker-b", nx=True, ex=30)

        assert first_claim is True
        assert second_claim is None
        assert await redis.get(key) == b"worker-a"
    finally:
        await redis.delete(key)
        await redis.aclose()


@pytest.mark.asyncio
async def test_postgres_for_update_serializes_concurrent_transactions() -> None:
    engine = sqlalchemy.ext.asyncio.create_async_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
    table = f"reliability_lock_{uuid.uuid4().hex}"
    sessions = sqlalchemy.ext.asyncio.async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with engine.begin() as connection:
            await connection.execute(
                sqlalchemy.text(f"CREATE TABLE public.{table} (id INTEGER PRIMARY KEY)")
            )
            await connection.execute(text(f"INSERT INTO public.{table} (id) VALUES (1)"))

        async with sessions() as first, sessions() as second:
            await first.begin()
            await second.begin()
            await first.execute(
                text(f"SELECT id FROM public.{table} WHERE id = 1 FOR UPDATE")
            )
            waiting_query = asyncio.create_task(
                second.execute(
                    text(f"SELECT id FROM public.{table} WHERE id = 1 FOR UPDATE")
                )
            )
            await asyncio.sleep(0.15)
            assert not waiting_query.done(), "second transaction bypassed the row lock"

            await first.commit()
            await asyncio.wait_for(waiting_query, timeout=5)
            await second.commit()
    finally:
        async with engine.begin() as connection:
            await connection.execute(text(f"DROP TABLE IF EXISTS public.{table}"))
        await engine.dispose()
