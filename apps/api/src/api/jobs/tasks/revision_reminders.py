"""Scheduled, idempotent reminders for due spaced-repetition topics."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import exists, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

logger = logging.getLogger(__name__)

BATCH_SIZE = 200
MAX_PUSH_ATTEMPTS = 5


def revision_reminders_enabled(preferences: object) -> bool:
    """Reminders are enabled by default; an explicit false value opts out."""
    if not isinstance(preferences, dict):
        return True
    return preferences.get("revisionReminders", True) is not False


def has_push_subscription(preferences: object) -> bool:
    if not isinstance(preferences, dict):
        return False
    subscription = preferences.get("push_subscription")
    return isinstance(subscription, dict) and bool(subscription.get("endpoint"))


def retry_delay_minutes(attempts: int) -> int:
    """Exponential retry delay, capped at six hours."""
    return min(5 * (2 ** max(attempts - 1, 0)), 360)


async def dispatch_due_revision_reminders(ctx: dict[str, object]) -> dict[str, int]:
    """Create one inbox reminder per due schedule and retry optional Web Push.

    The unique (schedule_id, scheduled_for) constraint makes inbox creation
    idempotent across worker restarts and overlapping cron executions.
    """
    from api.db.models.communications import Notification, RevisionReminderDelivery
    from api.db.models.identity import User, UserSettings
    from api.db.models.learning import RevisionSchedule
    from api.db.session import async_session_factory, set_rls_service_context
    from api.services.push_service import send_web_push_detailed

    now = datetime.now(UTC)
    created = 0
    sent = 0
    failed = 0

    async with async_session_factory() as session:
        await set_rls_service_context(session, "revision_reminders")
        due_rows = (
            await session.execute(
                select(RevisionSchedule, User, UserSettings)
                .join(User, User.id == RevisionSchedule.user_id)
                .outerjoin(UserSettings, UserSettings.user_id == User.id)
                .where(
                    RevisionSchedule.next_review_at <= now,
                    User.status == "active",
                    ~exists(
                        select(RevisionReminderDelivery.id).where(
                            RevisionReminderDelivery.schedule_id == RevisionSchedule.id,
                            (
                                RevisionReminderDelivery.scheduled_for
                                == RevisionSchedule.next_review_at
                            ),
                        )
                    ),
                )
                .order_by(RevisionSchedule.next_review_at.asc())
                .limit(BATCH_SIZE)
            )
        ).all()

        for schedule, user, user_settings in due_rows:
            preferences = (
                user_settings.custom_preferences
                if user_settings and isinstance(user_settings.custom_preferences, dict)
                else {}
            )
            if not revision_reminders_enabled(preferences):
                continue

            wants_push = has_push_subscription(preferences)
            delivery_id = uuid.uuid4()
            inserted_id = await session.scalar(
                pg_insert(RevisionReminderDelivery)
                .values(
                    id=delivery_id,
                    schedule_id=schedule.id,
                    user_id=user.id,
                    scheduled_for=schedule.next_review_at,
                    push_status="pending" if wants_push else "skipped",
                    push_attempts=0,
                    next_attempt_at=now if wants_push else None,
                    created_at=now,
                    updated_at=now,
                )
                .on_conflict_do_nothing(
                    index_elements=[
                        RevisionReminderDelivery.schedule_id,
                        RevisionReminderDelivery.scheduled_for,
                    ]
                )
                .returning(RevisionReminderDelivery.id)
            )
            if inserted_id is None:
                continue

            session.add(
                Notification(
                    id=uuid.uuid4(),
                    user_id=user.id,
                    title=f"Time to revise: {schedule.topic}",
                    body=(
                        f"Your scheduled revision for {schedule.topic} is due. "
                        "Review the topic, then try a short quiz."
                    ),
                    type="revision_reminder",
                    link="/quizzes",
                    read=False,
                    created_at=now,
                    updated_at=now,
                )
            )
            created += 1

        # Inbox creation and its idempotency record commit together.
        await session.commit()
        await set_rls_service_context(session, "revision_reminders")

        # Lock claimed push rows so concurrent workers cannot send duplicates.
        pending_rows = (
            await session.execute(
                select(RevisionReminderDelivery, RevisionSchedule, UserSettings)
                .join(
                    RevisionSchedule,
                    RevisionSchedule.id == RevisionReminderDelivery.schedule_id,
                )
                .outerjoin(UserSettings, UserSettings.user_id == RevisionReminderDelivery.user_id)
                .where(
                    RevisionReminderDelivery.push_status == "pending",
                    RevisionReminderDelivery.next_attempt_at <= now,
                )
                .order_by(RevisionReminderDelivery.next_attempt_at.asc())
                .limit(BATCH_SIZE)
                .with_for_update(skip_locked=True, of=RevisionReminderDelivery)
            )
        ).all()

        for delivery, schedule, user_settings in pending_rows:
            preferences: dict[str, Any] = (
                user_settings.custom_preferences
                if user_settings and isinstance(user_settings.custom_preferences, dict)
                else {}
            )
            if not revision_reminders_enabled(preferences):
                delivery.push_status = "skipped"
                delivery.next_attempt_at = None
                continue

            subscription = preferences.get("push_subscription")
            if not has_push_subscription(preferences):
                delivery.push_status = "skipped"
                delivery.next_attempt_at = None
                continue

            delivered, error_category = await send_web_push_detailed(
                subscription,
                title=f"Time to revise: {schedule.topic}",
                body=f"Your scheduled revision for {schedule.topic} is due.",
                url="/quizzes",
            )
            attempts = delivery.push_attempts + 1
            delivery.push_attempts = attempts

            if delivered:
                delivery.push_status = "sent"
                delivery.push_delivered_at = datetime.now(UTC)
                delivery.next_attempt_at = None
                delivery.error_category = None
                sent += 1
            else:
                delivery.error_category = error_category
                if error_category == "PUSH_SUBSCRIPTION_EXPIRED":
                    # A 404/410 means the browser endpoint is permanently gone.
                    preferences.pop("push_subscription", None)
                    if user_settings is not None:
                        user_settings.custom_preferences = preferences
                    delivery.push_status = "failed"
                    delivery.next_attempt_at = None
                    failed += 1
                elif attempts >= MAX_PUSH_ATTEMPTS:
                    delivery.push_status = "failed"
                    delivery.next_attempt_at = None
                    failed += 1
                else:
                    delivery.next_attempt_at = datetime.now(UTC) + timedelta(
                        minutes=retry_delay_minutes(attempts)
                    )

        await session.commit()

    logger.info(
        "Revision reminders processed: created=%d push_sent=%d push_failed=%d",
        created,
        sent,
        failed,
    )
    return {"created": created, "push_sent": sent, "push_failed": failed}
