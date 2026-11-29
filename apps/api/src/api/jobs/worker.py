"""
Arq background worker entrypoint.

Start with:
    uv run python -m api.jobs.worker

Configuration (from env):
    ARQ_REDIS_URL   — Redis connection (falls back to REDIS_URL if unset)
"""

from __future__ import annotations

from api.core.config import settings
from api.jobs.tasks.document_ingest import ingest_document


class WorkerSettings:
    """Arq WorkerSettings consumed by the arq CLI and by run_worker()."""

    # Lazily imported so the module loads even if arq is absent (factory guards this)
    @staticmethod
    def _redis_url() -> str:
        return settings.arq_redis_url or settings.redis_url

    functions = [ingest_document]
    redis_pool_settings: object = None  # set at startup via on_startup

    # Keep jobs alive for 10 minutes max
    job_timeout = 600

    # Retry failed jobs up to 3 times with exponential backoff
    max_tries = 3

    @classmethod
    async def on_startup(cls, ctx: dict[str, object]) -> None:
        import logging

        logging.getLogger("arq").setLevel(logging.INFO)

    @classmethod
    async def on_shutdown(cls, ctx: dict[str, object]) -> None:
        pass


if __name__ == "__main__":
    import asyncio

    try:
        import arq  # type: ignore[import-untyped]
    except ModuleNotFoundError as exc:
        raise SystemExit(
            "arq is required to run the background worker. Add it with: uv add arq"
        ) from exc

    asyncio.run(arq.run_worker(WorkerSettings))  # type: ignore[attr-defined]
