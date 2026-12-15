"""
Arq background worker entrypoint.

Start with:
    uv run python -m api.jobs.worker

Configuration (from env):
    ARQ_REDIS_URL   — Redis connection (falls back to REDIS_URL if unset)
"""

from __future__ import annotations

import logging

from arq import cron
from arq.connections import RedisSettings

from api.core.config import settings
from api.jobs.tasks.document_ingest import ingest_document
from api.jobs.tasks.revision_reminders import dispatch_due_revision_reminders


async def on_startup(ctx: dict[str, object]) -> None:
    logging.getLogger("arq").setLevel(logging.INFO)


async def on_shutdown(ctx: dict[str, object]) -> None:
    pass


class WorkerSettings:
    """Arq WorkerSettings consumed by the arq CLI and by run_worker()."""

    redis_settings = RedisSettings.from_dsn(settings.arq_redis_url or settings.redis_url)
    functions = [ingest_document, dispatch_due_revision_reminders]
    cron_jobs = [
        cron(
            dispatch_due_revision_reminders,
            minute={0, 15, 30, 45},
            unique=True,
        )
    ]
    on_startup = on_startup
    on_shutdown = on_shutdown

    poll_delay = 5.0  # default 0.5s; saves Upstash commands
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
