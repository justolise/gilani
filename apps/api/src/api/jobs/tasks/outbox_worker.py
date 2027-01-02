"""
Background Outbox Event Processor.
Processes pending rows in commerce.outbox_events, dispatches automatic
transactional emails via EmailService, and updates event status.
"""

from __future__ import annotations

import base64
import logging
import uuid
from datetime import UTC, datetime, timedelta
from html import escape
from typing import Any

import redis.asyncio as redis
from arq import create_pool
from arq.connections import RedisSettings
from sqlalchemy import or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.client import SupabaseAuthClient
from api.auth.provisioning import AuthenticatedPrincipal, invalidate_principal_cache
from api.core.cache import CacheService
from api.core.config import settings
from api.db.models.commerce import OutboxEvent
from api.db.models.communications import Notification
from api.db.models.identity import AccountDeletionRequest, User
from api.db.session import create_outbox_worker_session_factory
from api.email.templates import (
    base_email_template,
    contact_admin_notification_email,
    contact_auto_reply_email,
    escalation_created_email,
    escalation_resolved_email,
    mpesa_receipt_email,
    newsletter_welcome_email,
)
from api.services.email_service import EmailService
from api.services.invoice_service import (
    format_invoice_number,
    generate_payment_invoice_pdf,
    mask_phone_number,
)
from api.services.settings_service import SettingsService
from api.storage.factory import get_storage_adapter

logger = logging.getLogger(__name__)


async def _send_email_or_raise(email_service: EmailService, **kwargs: Any) -> None:
    """Treat provider-reported delivery failures as retryable outbox failures."""
    delivered = await email_service.send_email(**kwargs)
    if not delivered:
        category = email_service.last_error_category or "EMAIL_DELIVERY_FAILED"
        raise RuntimeError(f"Email delivery failed: {category}")


async def _assume_worker_role(session: AsyncSession, role_name: str) -> None:
    """Assume a dedicated worker role or fail closed.

    The connection must authenticate as the separately provisioned worker login.
    Application runtime connections are never allowed to fall back to GUC-based
    authorization or silently continue without the database role.
    """
    if role_name not in {"gilani_outbox_worker", "gilani_account_deletion_worker"}:
        raise ValueError("Unsupported worker database role.")
    can_set = await session.scalar(
        text("SELECT pg_has_role(session_user, :role_name, 'SET')"),
        {"role_name": role_name},
    )
    if can_set is not True:
        raise RuntimeError(f"Database login is not authorized to assume required role {role_name}.")
    await session.execute(text("RESET ROLE"))
    await session.execute(text(f"SET LOCAL ROLE {role_name}"))


async def process_outbox_events(
    session: AsyncSession,
    limit: int = 50,
    cache: CacheService | None = None,
) -> int:
    """
    Fetch and process up to `limit` pending outbox events.
    Returns the count of successfully processed events.
    """
    await _assume_worker_role(session, "gilani_outbox_worker")
    now = datetime.now(UTC)
    # The outbox contains private payloads. Only the dedicated worker context
    # can claim/update rows; account deletion switches to its narrower context
    # only while erasing the associated user's records.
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
    deleted_user_ids: list[uuid.UUID] = []

    for event in events:
        event.attempts = (event.attempts or 0) + 1
        payload = event.payload or {}
        try:
            event_type = event.event_type

            # Account-linked email events are re-authorized at delivery time.
            # Deletion can revoke an event after it was originally queued.
            owner_id_raw = payload.get("user_id")
            if owner_id_raw and event_type != "account.deletion.execute":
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

            if event_type == "account.deletion.execute":
                event.processing_stage = "provider_and_database_cleanup"
                user_id_raw = payload.get("user_id")
                if not user_id_raw:
                    raise ValueError("Account deletion event is missing its user ID.")
                user_id = uuid.UUID(str(user_id_raw))
                await _assume_worker_role(session, "gilani_account_deletion_worker")
                deletion_request = await session.scalar(
                    select(AccountDeletionRequest).where(
                        AccountDeletionRequest.outbox_event_id == event.id
                    )
                )
                if (
                    isinstance(deletion_request, AccountDeletionRequest)
                    and deletion_request.user_id != user_id
                ):
                    raise RuntimeError(
                        "Account deletion event user does not match its durable request."
                    )
                if isinstance(deletion_request, AccountDeletionRequest):
                    deletion_request.status = "processing"
                    deletion_request.processing_stage = "provider_and_database_cleanup"
                    deletion_request.attempts = event.attempts
                user = await session.scalar(select(User).where(User.id == user_id))
                if deletion_request is None and user is not None and user.status != "deleted":
                    raise RuntimeError(
                        "Account deletion event has no matching durable deletion request."
                    )
                if user is None or user.status == "deleted":
                    event.payload = {
                        "suppressed": True,
                        "reason": "account_already_deleted",
                    }
                    if isinstance(deletion_request, AccountDeletionRequest):
                        deletion_request.status = "completed"
                        deletion_request.processing_stage = "completed"
                        deletion_request.last_error_category = None
                        deletion_request.next_attempt_at = None
                        deletion_request.completed_at = datetime.now(UTC)
                else:
                    principal = AuthenticatedPrincipal(
                        user_id=user_id,
                        email=user.email,
                        roles=("student",),
                        status=user.status,
                    )
                    deletion_service = SettingsService(session=session, cache=cache)
                    await deletion_service.confirm_delete_account(
                        principal,
                        "",
                        otp_preverified=True,
                        commit=False,
                    )
                    deleted_user_ids.append(user_id)
                    event.processing_stage = "completed"
                    event.last_error_category = None
                    if isinstance(deletion_request, AccountDeletionRequest):
                        deletion_request.status = "completed"
                        deletion_request.processing_stage = "completed"
                        deletion_request.last_error_category = None
                        deletion_request.next_attempt_at = None
                        deletion_request.completed_at = datetime.now(UTC)
                await _assume_worker_role(session, "gilani_outbox_worker")

            elif event_type == "notification.contact_form_submitted":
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

            elif event_type == "admin.account_deletion.stalled":
                attempts = int(payload.get("attempts", 0))
                event_id = str(payload.get("deletion_event_id", "unknown"))
                stage = str(payload.get("stage", "unknown"))
                error_category = str(payload.get("error_category", "unknown"))
                delivered = await email_service.send_email(
                    to=settings.email_admin_address,
                    subject="GilaniAI account deletion job needs attention",
                    html_content=base_email_template(
                        heading="Account deletion job needs attention",
                        body=(
                            "<p>An account-deletion background job has repeatedly failed.</p>"
                            f"<p><strong>Job:</strong> <code>{escape(event_id)}</code><br>"
                            f"<strong>Attempts:</strong> {attempts}<br>"
                            f"<strong>Stage:</strong> {escape(stage)}<br>"
                            f"<strong>Last error category:</strong> "
                            f"{escape(error_category)}</p>"
                            "<p>Open the administrator console to inspect the job and retry it "
                            "after investigating the cause. No learner content is included.</p>"
                        ),
                        button_text="Open Admin Console",
                        button_url=f"{settings.app_url.rstrip('/')}/admin",
                    ),
                    plain_text=(
                        "A GilaniAI account-deletion job has repeatedly failed. "
                        f"Job: {event_id}; attempts: {attempts}; stage: {stage}; "
                        f"last error category: {error_category}. "
                        "Inspect the job in the administrator console. "
                        "No learner content is included."
                    ),
                )
                if not delivered:
                    raise RuntimeError(
                        email_service.last_error_category or "ADMIN_ALERT_EMAIL_FAILED"
                    )
            elif event_type == "admin.ai_provider_invoice_variance":
                variance_lines = payload.get("variance_lines", [])
                incomplete_lines = payload.get("incomplete_lines", [])
                if not isinstance(variance_lines, list) or not isinstance(incomplete_lines, list):
                    raise ValueError("Provider invoice alert contains invalid line collections.")
                if not variance_lines and not incomplete_lines:
                    raise ValueError("Provider invoice alert has no reconciliation issues.")
                safe_lines = []
                for line in variance_lines[:50]:
                    if not isinstance(line, dict):
                        raise ValueError(
                            "Provider invoice alert contains an invalid variance line."
                        )
                    safe_lines.append(
                        f"{line.get('model_key', 'unknown')!s}: "
                        f"reported ${line.get('reported_cost_usd', 'unknown')!s}, "
                        f"metered ${line.get('metered_cost_usd', 'unknown')!s}, "
                        f"variance ${line.get('variance_usd', 'unknown')!s}"
                    )
                incomplete_summaries = []
                for line in incomplete_lines[:50]:
                    if not isinstance(line, dict):
                        raise ValueError(
                            "Provider invoice alert contains an invalid incomplete line."
                        )
                    incomplete_summaries.append(
                        f"{line.get('model_key', 'unknown')!s}: "
                        f"{line.get('unpriced_usage_event_count', 0)} of "
                        f"{line.get('usage_event_count', 0)} usage events are unpriced"
                    )
                provider = str(payload.get("provider_key", "unknown"))
                invoice_reference = str(payload.get("invoice_reference", "unknown"))
                period_start = str(payload.get("period_start", "unknown"))
                period_end = str(payload.get("period_end", "unknown"))
                all_summaries = safe_lines + incomplete_summaries
                summary = "\n".join(all_summaries)
                html_summary = "\n".join(escape(line) for line in all_summaries)
                await _send_email_or_raise(
                    email_service,
                    to=settings.email_admin_address,
                    subject="GilaniAI AI provider invoice reconciliation needs review",
                    html_content=base_email_template(
                        heading="AI provider invoice reconciliation needs review",
                        body=(
                            "<p>Provider invoice reconciliation found cost variances "
                            "or unpriced usage.</p>"
                            f"<p><strong>Provider:</strong> {escape(provider)}<br>"
                            f"<strong>Invoice:</strong> {escape(invoice_reference)}<br>"
                            f"<strong>Period:</strong> {escape(period_start)} to "
                            f"{escape(period_end)}</p>"
                            f'<pre style="white-space:pre-wrap;color:#e5e7eb;'
                            f'background:#0f1117;padding:12px;border-radius:8px">'
                            f"{html_summary}</pre>"
                            "<p>Review the immutable invoice and metered usage in "
                            "Admin AI Billing.</p>"
                        ),
                        button_text="Open AI Billing",
                        button_url=f"{settings.app_url.rstrip('/')}/admin/ai-billing",
                    ),
                    plain_text=(
                        "Provider invoice reconciliation found cost variances or unpriced usage.\n"
                        f"Provider: {provider}\nInvoice: {invoice_reference}\n"
                        f"Period: {period_start} to {period_end}\n{summary}\n"
                        "Review the immutable invoice and metered usage in Admin AI Billing."
                    ),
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
                    await _send_email_or_raise(
                        email_service,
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

            elif event_type in ("subscription.activated", "wallet.tokens_credited"):
                raw_user_id = payload.get("user_id")
                if not raw_user_id:
                    raise ValueError(f"{event_type} event is missing user_id.")
                uid = uuid.UUID(str(raw_user_id))
                is_pro = event_type == "subscription.activated"
                tokens = int(payload.get("tokens", 0))
                if not is_pro and tokens <= 0:
                    raise ValueError("Wallet credit event must contain a positive token amount.")

                session.add(
                    Notification(
                        id=uuid.uuid4(),
                        user_id=uid,
                        title="Subscription activated" if is_pro else "Wallet credited",
                        body=(
                            "Your GilaniAI Pro subscription is now active."
                            if is_pro
                            else f"Your wallet was credited with {tokens:,} tokens."
                        ),
                        type="billing",
                        link="/billing",
                        read=False,
                        created_at=datetime.now(UTC),
                    )
                )

                raw_payment_id = payload.get("payment_id")
                if raw_payment_id:
                    user_email = (
                        await session.execute(select(User.email).where(User.id == uid))
                    ).scalar_one_or_none()
                    if user_email:
                        payment_uuid = uuid.UUID(str(raw_payment_id))
                        amount_kes = int(payload.get("amount_kes", 0))
                        currency = str(payload.get("currency") or "KES")
                        mpesa_receipt = str(payload.get("mpesa_receipt") or "CONFIRMED")
                        phone = mask_phone_number(str(payload.get("phone") or ""))
                        paid_at_raw = payload.get("paid_at")
                        paid_at = (
                            datetime.fromisoformat(str(paid_at_raw))
                            if paid_at_raw
                            else datetime.now(UTC)
                        )
                        expiry_raw = payload.get("expiry_date")
                        expires_at = datetime.fromisoformat(str(expiry_raw)) if expiry_raw else None
                        user_name = user_email.split("@")[0] if "@" in user_email else "Learner"
                        invoice_no = format_invoice_number(payment_uuid, paid_at)
                        plan_label = (
                            "GilaniAI Pro (30 Days)"
                            if is_pro
                            else f"GilaniAI Credit Top-up (+{tokens:,} credits)"
                        )
                        pdf_bytes = generate_payment_invoice_pdf(
                            invoice_number=invoice_no,
                            payment_id=payment_uuid,
                            user_name=user_name,
                            user_email=user_email,
                            phone=phone,
                            plan_key="pro" if is_pro else "topup",
                            amount_kes=amount_kes,
                            currency=currency,
                            mpesa_receipt=mpesa_receipt,
                            paid_at=paid_at,
                            topup_credits=0 if is_pro else tokens,
                            expires_at=expires_at,
                        )
                        pay_sub, pay_html, pay_text = mpesa_receipt_email(
                            user_name=user_name,
                            plan_label=plan_label,
                            amount_kes=amount_kes,
                            mpesa_receipt=mpesa_receipt,
                            phone=phone,
                            expiry_date=(
                                expires_at.astimezone(UTC).strftime("%b %d, %Y")
                                if expires_at
                                else None
                            ),
                            invoice_number=invoice_no,
                            topup_credits=None if is_pro else tokens,
                        )
                        await _send_email_or_raise(
                            email_service,
                            to=user_email,
                            subject=pay_sub,
                            html_content=pay_html,
                            plain_text=pay_text,
                            user_id=uid,
                            attachments=[
                                {
                                    "filename": f"GilaniAI-Invoice-{invoice_no}.pdf",
                                    "content": base64.b64encode(pdf_bytes).decode("ascii"),
                                }
                            ],
                        )

                raw_payment_id = payload.get("payment_id")
                if raw_payment_id:
                    user_email = (
                        await session.execute(select(User.email).where(User.id == uid))
                    ).scalar_one_or_none()
                    if user_email:
                        payment_uuid = uuid.UUID(str(raw_payment_id))
                        amount_kes = int(payload.get("amount_kes", 0))
                        currency = str(payload.get("currency") or "KES")
                        mpesa_receipt = str(payload.get("mpesa_receipt") or "CONFIRMED")
                        phone = mask_phone_number(str(payload.get("phone") or ""))
                        paid_at_raw = payload.get("paid_at")
                        paid_at = (
                            datetime.fromisoformat(str(paid_at_raw))
                            if paid_at_raw
                            else datetime.now(UTC)
                        )
                        expiry_raw = payload.get("expiry_date")
                        expires_at = datetime.fromisoformat(str(expiry_raw)) if expiry_raw else None
                        user_name = user_email.split("@")[0] if "@" in user_email else "Learner"
                        invoice_no = format_invoice_number(payment_uuid, paid_at)
                        plan_label = (
                            "GilaniAI Pro (30 Days)"
                            if is_pro
                            else f"GilaniAI Credit Top-up (+{tokens:,} credits)"
                        )
                        pdf_bytes = generate_payment_invoice_pdf(
                            invoice_number=invoice_no,
                            payment_id=payment_uuid,
                            user_name=user_name,
                            user_email=user_email,
                            phone=phone,
                            plan_key="pro" if is_pro else "topup",
                            amount_kes=amount_kes,
                            currency=currency,
                            mpesa_receipt=mpesa_receipt,
                            paid_at=paid_at,
                            topup_credits=0 if is_pro else tokens,
                            expires_at=expires_at,
                        )
                        pay_sub, pay_html, pay_text = mpesa_receipt_email(
                            user_name=user_name,
                            plan_label=plan_label,
                            amount_kes=amount_kes,
                            mpesa_receipt=mpesa_receipt,
                            phone=phone,
                            expiry_date=(
                                expires_at.astimezone(UTC).strftime("%b %d, %Y")
                                if expires_at
                                else None
                            ),
                            invoice_number=invoice_no,
                            topup_credits=None if is_pro else tokens,
                        )
                        await _send_email_or_raise(
                            email_service,
                            to=user_email,
                            subject=pay_sub,
                            html_content=pay_html,
                            plain_text=pay_text,
                            user_id=uid,
                            attachments=[
                                {
                                    "filename": f"GilaniAI-Invoice-{invoice_no}.pdf",
                                    "content": base64.b64encode(pdf_bytes).decode("ascii"),
                                }
                            ],
                        )

            elif event_type == "admin.ai_model_price_version_created":
                provider = str(payload.get("provider_key", "unknown"))
                model_key = str(payload.get("model_key", "unknown"))
                display_name = str(payload.get("display_name") or "Configured AI Model")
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
                    f"{display_name}, version {version}, "
                    f"effective {effective_from}; input {currency} {input_price} per million, "
                    f"output {currency} {output_price} per million."
                )
                await _send_email_or_raise(
                    email_service,
                    to=settings.email_admin_address,
                    subject="GilaniAI AI model pricing schedule updated",
                    html_content=base_email_template(
                        heading="AI model pricing schedule updated",
                        body=(
                            "<p>An administrator created a new immutable AI model "
                            "price version.</p>"
                            f"<p>{escape(summary)}</p>"
                            f'<p>Source: <a href="{escape(source_reference, quote=True)}" '
                            'style="color:#C96A3D">'
                            f"{escape(source_reference)}</a></p>"
                            "<p>This is an informational notice. It does not change existing "
                            "learner balances or historical usage charges.</p>"
                        ),
                        button_text="Open AI Billing",
                        button_url=f"{settings.app_url.rstrip('/')}/admin/ai-billing",
                    ),
                    plain_text=(
                        "An administrator created a new immutable AI model price version.\n"
                        f"{summary}\nSource: {source_reference}\n"
                        "This notice does not change existing learner balances or historical "
                        "usage charges."
                    ),
                )

            else:
                raise ValueError(f"Unsupported outbox event type: {event_type}")

            # Mark processed
            event.status = "processed"
            if event_type == "account.deletion.execute":
                event.processing_stage = "completed"
                event.last_error_category = None
            event.next_attempt_at = None
            event.processed_at = datetime.now(UTC)
            processed_count += 1

        except Exception as exc:
            if event.event_type == "account.deletion.execute":
                await _assume_worker_role(session, "gilani_outbox_worker")
            logger.error(
                "Error processing outbox event %s (%s): %s",
                event.id,
                event.event_type,
                exc,
            )
            delay_seconds = min(3600, 30 * (2 ** min(event.attempts - 1, 7)))
            if event.event_type == "account.deletion.execute":
                event.processing_stage = "retry_wait"
                event.last_error_category = type(exc).__name__[:80]
                # Notify administrators once after repeated failures. The alert
                # contains operational metadata only, never the learner identity
                # or private account payload. The source event is row-locked, so
                # this flag and alert insertion commit atomically.
                if event.attempts >= 3 and not payload.get("stalled_alert_queued"):
                    event.payload = {**payload, "stalled_alert_queued": True}
                    session.add(
                        OutboxEvent(
                            id=uuid.uuid4(),
                            event_type="admin.account_deletion.stalled",
                            payload={
                                "deletion_event_id": str(event.id),
                                "attempts": event.attempts,
                                "stage": event.processing_stage,
                                "error_category": event.last_error_category,
                            },
                            status="pending",
                            attempts=0,
                            next_attempt_at=None,
                            processed_at=None,
                            created_at=datetime.now(UTC),
                        )
                    )
            if event.event_type == "account.deletion.execute":
                # Deletion jobs remain retryable until external and database cleanup succeeds.
                event.status = "pending"
                event.next_attempt_at = datetime.now(UTC) + timedelta(seconds=delay_seconds)
                deletion_request = await session.scalar(
                    select(AccountDeletionRequest).where(
                        AccountDeletionRequest.outbox_event_id == event.id
                    )
                )
                try:
                    event_user_id = uuid.UUID(str(payload.get("user_id")))
                except (ValueError, TypeError):
                    event_user_id = None
                if (
                    isinstance(deletion_request, AccountDeletionRequest)
                    and event_user_id is not None
                    and deletion_request.user_id == event_user_id
                ):
                    deletion_request.status = "retry_wait"
                    deletion_request.processing_stage = event.processing_stage
                    deletion_request.attempts = event.attempts
                    deletion_request.next_attempt_at = event.next_attempt_at
                    deletion_request.last_error_category = event.last_error_category
            elif event.attempts >= 8:
                event.status = "failed"
                event.next_attempt_at = None
            else:
                event.status = "pending"
                event.next_attempt_at = datetime.now(UTC) + timedelta(seconds=delay_seconds)

    await session.commit()
    for user_id in deleted_user_ids:
        invalidate_principal_cache(user_id)
    return processed_count


async def process_outbox_events_in_worker(limit: int = 50) -> int:
    """Process durable outbox rows using the isolated worker database login."""
    redis_client = redis.from_url(
        settings.redis_url,
        socket_connect_timeout=settings.redis_timeout_seconds,
        socket_timeout=settings.redis_timeout_seconds,
        health_check_interval=30,
    )
    worker_engine = None
    try:
        worker_engine, worker_session_factory = create_outbox_worker_session_factory()
        async with worker_session_factory() as session:
            return await process_outbox_events(
                session,
                limit=limit,
                cache=CacheService(redis_client),
            )
    finally:
        if worker_engine is not None:
            await worker_engine.dispose()
        await redis_client.aclose()


async def dispatch_outbox_in_background(limit: int = 20) -> None:
    """Enqueue outbox processing without exposing worker DB credentials to the API."""
    pool = None
    try:
        pool = await create_pool(
            RedisSettings.from_dsn(settings.arq_redis_url or settings.redis_url)
        )
        await pool.enqueue_job("dispatch_outbox_task", limit=limit)
    except Exception as exc:
        # The durable outbox remains pending and the worker's scheduled poll
        # will recover it if this best-effort enqueue cannot reach Redis.
        logger.warning("Could not enqueue background outbox dispatch: %s", exc)
    finally:
        if pool is not None:
            await pool.aclose()
