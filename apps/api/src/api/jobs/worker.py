"""
Arq background worker entrypoint.

Start with:
    uv run python -m api.jobs.worker

Configuration (from env):
    ARQ_REDIS_URL   — Redis connection (falls back to REDIS_URL if unset)
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from arq import cron
from arq.connections import RedisSettings
from sqlalchemy import update

from api.core.config import settings
from api.db.models.knowledge import Note
from api.db.models.learning import Message
from api.db.session import async_session_factory
from api.jobs.tasks.document_ingest import ingest_document, ingest_global_resource
from api.jobs.tasks.outbox_worker import dispatch_outbox_in_background
from api.jobs.tasks.revision_reminders import dispatch_due_revision_reminders
from api.jobs.tasks.thread_title import generate_thread_title_task


async def fail_stale_note_ingestions(ctx: dict[str, object]) -> None:
    """Move abandoned processing notes to failed so users can retry them."""
    cutoff = datetime.now(UTC) - timedelta(minutes=45)
    async with async_session_factory() as session:
        async with session.begin():
            result = await session.execute(
                update(Note)
                .where(Note.status == "processing", Note.updated_at < cutoff)
                .values(status="failed")
                .returning(Note.id)
            )
            failed_count = len(result.scalars().all())
    if failed_count:
        logging.getLogger(__name__).warning(
            "Marked %d stale note ingestions as failed",
            failed_count,
        )


async def recover_stale_chat_streams(ctx: dict[str, object]) -> None:
    """Mark abandoned assistant streams interrupted while preserving checkpointed text.

    A 20-minute cutoff avoids racing normal requests while ensuring crashed workers
    do not leave messages in the streaming state indefinitely.
    """
    cutoff = datetime.now(UTC) - timedelta(minutes=20)
    async with async_session_factory() as session:
        async with session.begin():
            result = await session.execute(
                update(Message)
                .where(
                    Message.role == "assistant",
                    Message.status == "streaming",
                    Message.updated_at < cutoff,
                )
                .values(status="interrupted", updated_at=datetime.now(UTC))
                .returning(Message.id)
            )
            recovered_count = len(result.scalars().all())
    if recovered_count:
        logging.getLogger(__name__).warning(
            "Marked %d stale assistant streams interrupted",
            recovered_count,
        )


async def dispatch_outbox_task(ctx: dict[str, object]) -> None:
    """Arq entrypoint for durable transactional outbox delivery."""
    await dispatch_outbox_in_background(limit=50)


async def on_startup(ctx: dict[str, object]) -> None:
    logging.getLogger("arq").setLevel(logging.INFO)
    try:
        await fail_stale_note_ingestions(ctx)
    except Exception:
        # A temporary database outage must not prevent the worker from starting.
        logging.getLogger(__name__).exception("Initial stale-note recovery failed")


async def on_shutdown(ctx: dict[str, object]) -> None:
    pass


class WorkerSettings:
    """Arq WorkerSettings consumed by the arq CLI and by run_worker()."""

    redis_settings = RedisSettings.from_dsn(settings.arq_redis_url or settings.redis_url)
    redis_settings.conn_timeout = 10
    redis_settings.conn_retries = 5
    redis_settings.conn_retry_delay = 2
    functions = [
        ingest_document,
        ingest_global_resource,
        dispatch_due_revision_reminders,
        fail_stale_note_ingestions,
        recover_stale_chat_streams,
        dispatch_outbox_task,
        generate_thread_title_task,
    ]
    cron_jobs = [
        cron(
            dispatch_due_revision_reminders,
            minute={0, 15, 30, 45},
            unique=True,
        ),
        cron(
            fail_stale_note_ingestions,
            minute={0, 15, 30, 45},
            unique=True,
        ),
        cron(
            recover_stale_chat_streams,
            minute={0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55},
            unique=True,
        ),
        cron(
            dispatch_outbox_task,
            minute={0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55},
            unique=True,
        ),
    ]
    on_startup = on_startup
    on_shutdown = on_shutdown

    poll_delay = 20.0  # default 0.5s; reduces idle Upstash Redis commands
    health_check_interval = 3600
    job_timeout = 600
    max_tries = 3


if __name__ == "__main__":
    import asyncio

    try:
        import arq  # type: ignore[import-untyped]
    except ModuleNotFoundError as exc:
        raise SystemExit(
            "arq is required to run the background worker. Add it with: uv add arq"
        ) from exc

    asyncio.run(arq.run_worker(WorkerSettings))  # type: ignore[attr-defined]
