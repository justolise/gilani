"""
Background Outbox Event Processor.
Processes pending rows in commerce.outbox_events, dispatches automatic
transactional emails via EmailService, and updates event status.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta
from html import escape
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.client import SupabaseAuthClient
from api.core.config import settings
from api.db.models.commerce import OutboxEvent
from api.db.models.communications import Notification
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
from api.storage.factory import get_storage_adapter

logger = logging.getLogger(__name__)


async def _send_email_or_raise(email_service: EmailService, **kwargs: Any) -> None:
    """Treat provider-reported delivery failures as retryable outbox failures."""
    delivered = await email_service.send_email(**kwargs)
    if not delivered:
        category = email_service.last_error_category or "EMAIL_DELIVERY_FAILED"
        raise RuntimeError(f"Email delivery failed: {category}")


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
                    await _send_email_or_raise(
                        email_service,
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
                    await _send_email_or_raise(
                        email_service,
                        to=email,
                        subject=rep_sub,
                        html_content=rep_html,
                        plain_text=rep_text,
                    )

            elif event_type == "notification.newsletter_subscribed":
                email = str(payload.get("email", ""))
                if email:
                    nl_sub, nl_html, nl_text = newsletter_welcome_email(email=email)
                    await _send_email_or_raise(
                        email_service,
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
                    await _send_email_or_raise(
                        email_service,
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
                    await _send_email_or_raise(
                        email_service,
                        to=email,
                        subject=esc_sub,
                        html_content=esc_html,
                        plain_text=esc_text,
                    )

            elif event_type == "learning.escalation_created":
                email = str(payload.get("email", ""))
                if email:
                    recipient_name = str(payload.get("recipient_name", "Teacher"))
                    student_name = str(payload.get("student_name", "Student"))
                    convo_title = str(payload.get("conversation_title", "Study Session"))
                    reason = payload.get("reason")

                    esc_sub, esc_html, esc_text = escalation_created_email(
                        recipient_name=recipient_name,
                        student_name=student_name,
                        conversation_title=convo_title,
                        reason=str(reason) if reason else None,
                    )
                    await _send_email_or_raise(
                        email_service,
                        to=email,
                        subject=esc_sub,
                        html_content=esc_html,
                        plain_text=esc_text,
                    )

            elif event_type == "identity.delete_auth_user":
                expected_issuer = settings.auth_issuer.rstrip("/")
                if not expected_issuer:
                    raise RuntimeError("AUTH_ISSUER must be configured for account deletion.")

                storage_keys = payload.get("storage_keys", [])
                if not isinstance(storage_keys, list):
                    raise ValueError("Account deletion event storage_keys must be a list.")
                if storage_keys:
                    storage = get_storage_adapter()
                    for storage_key in storage_keys:
                        if not isinstance(storage_key, str) or not storage_key:
                            raise ValueError(
                                "Account deletion event contains an invalid storage key."
                            )
                        await storage.delete_object(key=storage_key)

                identities = payload.get("identities", [])
                if not isinstance(identities, list) or not identities:
                    raise ValueError("Account deletion event has no external identities.")

                auth_client = SupabaseAuthClient()
                matched_identities = 0
                for identity in identities:
                    if not isinstance(identity, dict):
                        raise ValueError("Account deletion event contains an invalid identity.")
                    issuer = str(identity.get("issuer", "")).rstrip("/")
                    subject = str(identity.get("subject", "")).strip()
                    if issuer != expected_issuer:
                        continue
                    if not subject:
                        raise ValueError("Account deletion event contains an empty Auth subject.")
                    await auth_client.delete_user(subject)
                    matched_identities += 1
                if matched_identities == 0:
                    raise ValueError(
                        "Account deletion event has no identity for the configured Auth issuer."
                    )

            elif event_type == "subscription.activated":
                raw_user_id = payload.get("user_id")
                if not raw_user_id:
                    raise ValueError("Subscription activation event is missing user_id.")
                session.add(
                    Notification(
                        id=uuid.uuid4(),
                        user_id=uuid.UUID(str(raw_user_id)),
                        title="Subscription activated",
                        body="Your GilaniAI Pro subscription is now active.",
                        type="billing",
                        link="/billing",
                        read=False,
                        created_at=datetime.now(UTC),
                    )
                )

            elif event_type == "wallet.tokens_credited":
                raw_user_id = payload.get("user_id")
                if not raw_user_id:
                    raise ValueError("Wallet credit event is missing user_id.")
                tokens = int(payload.get("tokens", 0))
                if tokens <= 0:
                    raise ValueError("Wallet credit event must contain a positive token amount.")
                session.add(
                    Notification(
                        id=uuid.uuid4(),
                        user_id=uuid.UUID(str(raw_user_id)),
                        title="Wallet credited",
                        body=f"Your wallet was credited with {tokens:,} tokens.",
                        type="billing",
                        link="/billing",
                        read=False,
                        created_at=datetime.now(UTC),
                    )
                )

            elif event_type == "admin.ai_model_price_version_created":
                provider = str(payload.get("provider_key", "unknown"))
                model_key = str(payload.get("model_key", "unknown"))
                display_name = str(payload.get("display_name", model_key))
                version = int(payload.get("version", 0))
                currency = str(payload.get("currency", "USD"))
                input_price = str(payload.get("input_usd_per_million", "unknown"))
                output_price = str(payload.get("output_usd_per_million", "unknown"))
                effective_from = str(payload.get("effective_from", "unknown"))
                source_reference = str(payload.get("source_reference", ""))
                if version < 1 or not provider or not model_key:
                    raise ValueError("AI model price alert contains invalid model details.")
                if not source_reference.startswith(("https://", "http://")):
                    raise ValueError("AI model price alert contains an invalid source reference.")
                summary = (
                    f"{display_name} ({provider}/{model_key}), version {version}, "
                    f"effective {effective_from}; input {currency} {input_price} per million, "
                    f"output {currency} {output_price} per million."
                )
                await _send_email_or_raise(
                    email_service,
                    to=settings.email_admin_address,
                    subject="GilaniAI AI model pricing schedule updated",
                    html_content=(
                        "<p>An administrator created a new immutable AI provider price version.</p>"
                        f"<p>{escape(summary)}</p>"
                        f'<p>Source: <a href="{escape(source_reference, quote=True)}">'
                        f"{escape(source_reference)}</a></p>"
                        "<p>This is an informational notice. It does not change existing "
                        "learner balances or historical usage charges.</p>"
                    ),
                    plain_text=(
                        "An administrator created a new immutable AI provider price version.\n"
                        f"{summary}\nSource: {source_reference}\n"
                        "This notice does not change existing learner balances or historical "
                        "usage charges."
                    ),
                )

            else:
                raise ValueError(f"Unsupported outbox event type: {event_type}")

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
