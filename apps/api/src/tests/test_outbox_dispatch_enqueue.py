"""Unit tests for API-side outbox enqueueing without worker DB credentials."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from api.core.config import settings
from api.db.session import create_outbox_worker_session_factory
from api.jobs.tasks.outbox_worker import dispatch_outbox_in_background


@pytest.mark.asyncio
async def test_api_dispatch_only_enqueues_arq_job(monkeypatch: pytest.MonkeyPatch) -> None:
    pool = SimpleNamespace(
        enqueue_job=AsyncMock(return_value=object()),
        aclose=AsyncMock(),
    )
    create_pool = AsyncMock(return_value=pool)
    monkeypatch.setattr(
        "api.jobs.tasks.outbox_worker.create_pool",
        create_pool,
    )

    await dispatch_outbox_in_background(limit=7)

    create_pool.assert_awaited_once()
    pool.enqueue_job.assert_awaited_once_with("dispatch_outbox_task", limit=7)
    pool.aclose.assert_awaited_once()


@pytest.mark.asyncio
async def test_api_dispatch_closes_arq_pool_when_enqueue_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pool = SimpleNamespace(
        enqueue_job=AsyncMock(side_effect=RuntimeError("redis unavailable")),
        aclose=AsyncMock(),
    )
    monkeypatch.setattr(
        "api.jobs.tasks.outbox_worker.create_pool",
        AsyncMock(return_value=pool),
    )

    # Enqueue is best-effort; the durable outbox is recovered by the worker poll.
    await dispatch_outbox_in_background(limit=3)

    pool.enqueue_job.assert_awaited_once_with("dispatch_outbox_task", limit=3)
    pool.aclose.assert_awaited_once()


def test_worker_database_factory_requires_dedicated_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "outbox_worker_database_url", "")
    monkeypatch.setattr(settings, "outbox_worker_login_role", "")
    with pytest.raises(RuntimeError, match="OUTBOX_WORKER_DATABASE_URL"):
        create_outbox_worker_session_factory()


def test_worker_database_factory_rejects_api_runtime_login(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        settings,
        "database_url",
        "postgresql+asyncpg://gilani_runtime:runtime-secret@localhost/gilani_test",
    )
    monkeypatch.setattr(
        settings,
        "database_migration_role",
        "gilani_migrator",
    )
    monkeypatch.setattr(
        settings,
        "outbox_worker_database_url",
        "postgresql+asyncpg://gilani_runtime:runtime-secret@localhost/gilani_test",
    )
    monkeypatch.setattr(settings, "outbox_worker_login_role", "gilani_runtime")
    with pytest.raises(RuntimeError, match="dedicated login"):
        create_outbox_worker_session_factory()


def test_worker_database_factory_rejects_different_database(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        settings,
        "database_url",
        "postgresql+asyncpg://gilani_runtime:runtime-secret@localhost/gilani_test",
    )
    monkeypatch.setattr(settings, "database_migration_role", "gilani_migrator")
    monkeypatch.setattr(
        settings,
        "outbox_worker_database_url",
        "postgresql+asyncpg://gilani_outbox_login:worker-secret@localhost/other_db",
    )
    monkeypatch.setattr(settings, "outbox_worker_login_role", "gilani_outbox_login")
    with pytest.raises(RuntimeError, match="same database"):
        create_outbox_worker_session_factory()


def test_worker_database_factory_accepts_supavisor_pooler_username(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        settings,
        "database_url",
        "postgresql+asyncpg://gilani_api.projref:runtime-secret@aws-0-eu-west-1.pooler.supabase.com:5432/postgres",
    )
    monkeypatch.setattr(settings, "database_migration_role", "")
    monkeypatch.setattr(
        settings,
        "outbox_worker_database_url",
        "postgresql+asyncpg://gilani_worker_login.projref:worker-secret@aws-0-eu-west-1.pooler.supabase.com:5432/postgres",
    )
    monkeypatch.setattr(settings, "outbox_worker_login_role", "gilani_worker_login")
    worker_engine, worker_factory = create_outbox_worker_session_factory()
    assert worker_engine is not None
    assert worker_factory is not None
