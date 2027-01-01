"""
Arq background worker entrypoint.

Start with:
    uv run python -m api.jobs.worker

Configuration (from env):
    ARQ_REDIS_URL   — Redis connection (falls back to REDIS_URL if unset)
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta

from arq import cron
from arq.connections import RedisSettings
from sqlalchemy import func, select, update

from api.core.config import settings
from api.db.models.ai_billing import AICreditReservation, AIUsageEvent
from api.db.models.audit import AuditLog
from api.db.models.knowledge import Note
from api.db.models.learning import Message
from api.db.session import (
    async_session_factory,
    set_rls_service_context,
    set_rls_user_context,
)
from api.jobs.tasks.document_ingest import ingest_document, ingest_global_resource
from api.jobs.tasks.outbox_worker import process_outbox_events_in_worker
from api.jobs.tasks.revision_reminders import dispatch_due_revision_reminders
from api.jobs.tasks.thread_title import generate_thread_title_task
from api.services.ai_credit_billing_service import AICreditBillingService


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


async def reconcile_expired_ai_reservations(ctx: dict[str, object]) -> int:
    """Settle expired reservations from recorded usage or hold them for admin review.

    A reservation without a usage event is never automatically refunded: the
    provider call may have completed just before a worker crashed.
    """
    now = datetime.now(UTC)
    reconciliation_cutoff = now - timedelta(minutes=10)
    async with async_session_factory() as scan_session:
        await set_rls_service_context(scan_session, "billing_reconciliation")
        result = await scan_session.execute(
            select(
                AICreditReservation.id,
                AICreditReservation.user_id,
                AICreditReservation.operation_id,
            )
            .where(
                AICreditReservation.status == "reserved",
                AICreditReservation.expires_at <= reconciliation_cutoff,
            )
            .order_by(AICreditReservation.expires_at.asc())
            .limit(100)
        )
        candidates = [(row.id, row.user_id, row.operation_id) for row in result.all()]
        await scan_session.commit()

    reconciled_count = 0
    logger = logging.getLogger(__name__)
    for reservation_id, user_id, operation_id in candidates:
        async with async_session_factory() as session:
            try:
                await set_rls_user_context(session, user_id)
                reservation_result = await session.execute(
                    select(AICreditReservation)
                    .where(AICreditReservation.id == reservation_id)
                    .with_for_update()
                )
                reservation = reservation_result.scalar_one_or_none()
                if (
                    reservation is None
                    or reservation.status != "reserved"
                    or reservation.expires_at > reconciliation_cutoff
                ):
                    continue

                usage_result = await session.execute(
                    select(func.count(AIUsageEvent.id)).where(
                        AIUsageEvent.operation_id == operation_id,
                        AIUsageEvent.user_id == user_id,
                        AIUsageEvent.billing_scope == "user",
                    )
                )
                usage_event_count = int(usage_result.scalar_one() or 0)
                settled = await AICreditBillingService(session).settle_from_usage(
                    user_id=user_id,
                    operation_id=operation_id,
                )
                if settled.status not in {"settled", "needs_review"}:
                    continue

                session.add(
                    AuditLog(
                        id=uuid.uuid4(),
                        actor_id=None,
                        action="ai_billing.expired_reservation_reconciled",
                        subject_id=reservation.id,
                        request_id=None,
                        metadata_={
                            "user_id": str(user_id),
                            "operation_id": str(operation_id),
                            "usage_event_count": usage_event_count,
                            "reservation_status": settled.status,
                            "reserved_credits": reservation.reserved_credits,
                        },
                        created_at=now,
                    )
                )
                await session.commit()
                reconciled_count += 1
            except Exception:
                logger.exception(
                    "Failed to reconcile expired AI reservation %s",
                    reservation_id,
                )
    if reconciled_count:
        logger.info("Reconciled %d expired AI credit reservations", reconciled_count)
    return reconciled_count


async def dispatch_outbox_task(ctx: dict[str, object], limit: int = 50) -> None:
    """Arq entrypoint for durable transactional outbox delivery."""
    await process_outbox_events_in_worker(limit=limit)


async def on_startup(ctx: dict[str, object]) -> None:
    logging.getLogger("arq").setLevel(logging.INFO)
    try:
        await fail_stale_note_ingestions(ctx)
    except Exception:
        # A temporary database outage must not prevent the worker from starting.
        logging.getLogger(__name__).exception("Initial stale-note recovery failed")
    try:
        await reconcile_expired_ai_reservations(ctx)
    except Exception:
        logging.getLogger(__name__).exception("Initial AI billing reconciliation failed")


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
        reconcile_expired_ai_reservations,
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
        cron(
            reconcile_expired_ai_reservations,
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
