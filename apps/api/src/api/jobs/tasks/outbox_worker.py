"""
Background Outbox Event Processor.
Processes pending rows in commerce.outbox_events, dispatches automatic
transactional emails via EmailService, and updates event status.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.config import settings
from api.db.models.commerce import OutboxEvent
from api.db.models.identity import User
from api.db.session import async_session_factory
from api.email.templates import (
    contact_admin_notification_email,
    contact_auto_reply_email,
    escalation_created_email,
    escalation_resolved_email,
    mpesa_receipt_email,
    newsletter_welcome_email,
)
from api.services.email_service import EmailService

logger = logging.getLogger(__name__)


async def process_outbox_events(
    session: AsyncSession,
    limit: int = 50,
) -> int:
    """
    Fetch and process up to `limit` pending outbox events.
    Returns the count of successfully processed events.
    """
    now = datetime.now(UTC)
    stmt = (
        select(OutboxEvent)
        .where(
            OutboxEvent.status == "pending",
            or_(
                OutboxEvent.next_attempt_at.is_(None),
                OutboxEvent.next_attempt_at <= now,
            ),
        )
        .order_by(OutboxEvent.created_at.asc())
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    events = list((await session.execute(stmt)).scalars().all())
    if not events:
        return 0

    email_service = EmailService(session=session)
    processed_count = 0

    for event in events:
        event.attempts = (event.attempts or 0) + 1
        try:
            payload = event.payload or {}
            event_type = event.event_type

            # Account-linked email events are re-authorized at delivery time.
            # Deletion can revoke an event after it was originally queued.
            owner_id_raw = payload.get("user_id")
            if owner_id_raw:
                try:
                    owner_id = uuid.UUID(str(owner_id_raw))
                except (ValueError, TypeError):
                    owner_id = None
                account_active = bool(
                    owner_id
                    and await session.scalar(
                        select(User.id).where(
                            User.id == owner_id,
                            User.status == "active",
                        )
                    )
                )
                if not account_active:
                    event.payload = {
                        "suppressed": True,
                        "reason": "account_inactive_or_deleted",
                    }
                    event.status = "processed"
                    event.next_attempt_at = None
                    event.processed_at = datetime.now(UTC)
                    processed_count += 1
                    continue

            if event_type == "notification.contact_form_submitted":
                name = str(payload.get("name", "Student"))
                email = str(payload.get("email", ""))
                subject_text = payload.get("subject")
                category = str(payload.get("category", "general"))
                message = str(payload.get("message", ""))

                if email:
                    # 1. Notify Admin
                    adm_sub, adm_html, adm_text = contact_admin_notification_email(
                        name=name,
                        email=email,
                        subject_text=str(subject_text) if subject_text else None,
                        category=category,
                        message=message,
                    )
                    await email_service.send_email(
                        to=settings.email_admin_address,
                        subject=adm_sub,
                        html_content=adm_html,
                        plain_text=adm_text,
                        reply_to=email,
                    )

                    # 2. Auto-reply to sender
                    rep_sub, rep_html, rep_text = contact_auto_reply_email(
                        name=name,
                        subject_text=str(subject_text) if subject_text else None,
                        category=category,
                    )
                    await email_service.send_email(
                        to=email,
                        subject=rep_sub,
                        html_content=rep_html,
                        plain_text=rep_text,
                    )

            elif event_type == "notification.newsletter_subscribed":
                email = str(payload.get("email", ""))
                if email:
                    nl_sub, nl_html, nl_text = newsletter_welcome_email(email=email)
                    await email_service.send_email(
                        to=email,
                        subject=nl_sub,
                        html_content=nl_html,
                        plain_text=nl_text,
                        include_newsletter_unsubscribe=True,
                    )

            elif event_type in (
                "commerce.subscription_activated",
                "commerce.token_topup_completed",
            ):
                email = str(payload.get("email", ""))
                if email:
                    user_name = str(payload.get("user_name", "Student"))
                    plan_label = str(payload.get("plan_label", "GilaniAI Pro"))
                    amount_kes = int(payload.get("amount_kes", 0))
                    mpesa_receipt = str(payload.get("mpesa_receipt", "N/A"))
                    phone = str(payload.get("phone", ""))
                    expiry_date = payload.get("expiry_date")

                    pay_sub, pay_html, pay_text = mpesa_receipt_email(
                        user_name=user_name,
                        plan_label=plan_label,
                        amount_kes=amount_kes,
                        mpesa_receipt=mpesa_receipt,
                        phone=phone,
                        expiry_date=str(expiry_date) if expiry_date else None,
                    )
                    uid_raw = payload.get("user_id")
                    uid = uuid.UUID(str(uid_raw)) if uid_raw else None
                    await email_service.send_email(
                        to=email,
                        subject=pay_sub,
                        html_content=pay_html,
                        plain_text=pay_text,
                        user_id=uid,
                    )

            elif event_type == "learning.escalation_resolved":
                email = str(payload.get("email", ""))
                if email:
                    user_name = str(payload.get("user_name", "Student"))
                    convo_title = str(payload.get("conversation_title", "Chat"))
                    teacher_name = str(payload.get("teacher_name", "GilaniAI Teacher"))
                    notes = payload.get("notes")
                    convo_id = payload.get("conversation_id")

                    esc_sub, esc_html, esc_text = escalation_resolved_email(
                        user_name=user_name,
                        conversation_title=convo_title,
                        teacher_name=teacher_name,
                        resolution_notes=str(notes) if notes else None,
                        conversation_id=str(convo_id) if convo_id else None,
                    )
                    await email_service.send_email(
                        to=email,
                        subject=esc_sub,
                        html_content=esc_html,
                        plain_text=esc_text,
                    )

            elif event_type == "learning.escalation_created":
                # Outbox delivery can happen after the original request. Recheck
                # live teacher/student authorization immediately before sending;
                # never deliver a stale queued learner notification after revocation.
                teacher_id_raw = payload.get("teacher_id")
                student_id_raw = payload.get("student_id")
                authorized = False
                if teacher_id_raw and student_id_raw:
                    authorized = bool(
                        await session.scalar(
                            text(
                                "SELECT identity.teacher_can_review_student("
                                ":teacher_id, :student_id)"
                            ),
                            {
                                "teacher_id": uuid.UUID(str(teacher_id_raw)),
                                "student_id": uuid.UUID(str(student_id_raw)),
                            },
                        )
                    )

                email = str(payload.get("email", ""))
                if authorized and email:
                    recipient_name = str(payload.get("recipient_name", "Teacher"))

                    # Email is only a generic alert. Learner identity, conversation
                    # titles, and escalation reasons stay inside the authorized app.
                    esc_sub, esc_html, esc_text = escalation_created_email(
                        recipient_name=recipient_name,
                        student_name="A student",
                        conversation_title="a study session",
                        reason=None,
                    )
                    await email_service.send_email(
                        to=email,
                        subject=esc_sub,
                        html_content=esc_html,
                        plain_text=esc_text,
                    )
                else:
                    # Do not retain learner content in an event that is no
                    # longer eligible for delivery.
                    event.payload = {
                        "suppressed": True,
                        "reason": "teacher_student_relationship_revoked",
                    }
                    logger.info(
                        "Suppressing stale or unscoped escalation email event %s",
                        event.id,
                    )

            # Mark processed
            event.status = "processed"
            event.next_attempt_at = None
            event.processed_at = datetime.now(UTC)
            processed_count += 1

        except Exception as exc:
            logger.error(
                "Error processing outbox event %s (%s): %s",
                event.id,
                event.event_type,
                exc,
            )
            if event.attempts >= 8:
                event.status = "failed"
                event.next_attempt_at = None
            else:
                # Bounded exponential backoff; the Arq worker retries this event.
                delay_seconds = min(3600, 30 * (2 ** (event.attempts - 1)))
                event.status = "pending"
                event.next_attempt_at = datetime.now(UTC) + timedelta(seconds=delay_seconds)

    await session.commit()
    return processed_count


async def dispatch_outbox_in_background(limit: int = 20) -> None:
    """Best-effort immediate outbox processor for FastAPI BackgroundTasks."""
    try:
        async with async_session_factory() as session:
            await process_outbox_events(session, limit=limit)
    except Exception as exc:
        logger.warning("Background outbox dispatch failed: %s", exc)
