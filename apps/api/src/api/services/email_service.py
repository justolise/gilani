"""
Transactional email delivery service for GilaniAI.
Supports Resend API and graceful development mock fallback.
All dispatched emails are logged to communications.notification_logs without secrets.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.config import settings
from api.core.http_client import pooled_http_client
from api.db.models.communications import NewsletterSubscriber, NotificationLog
from api.services.newsletter_service import create_unsubscribe_token

logger = logging.getLogger(__name__)


class EmailService:
    def __init__(self, session: AsyncSession | None = None) -> None:
        self._session = session
        self.last_error_category: str | None = None

    async def send_email(
        self,
        *,
        to: str | list[str],
        subject: str,
        html_content: str,
        plain_text: str | None = None,
        from_name: str | None = None,
        from_email: str | None = None,
        reply_to: str | None = None,
        user_id: uuid.UUID | None = None,
        include_newsletter_unsubscribe: bool = False,
        attachments: list[dict[str, str]] | None = None,
    ) -> bool:
        """
        Send a transactional email. If RESEND_API_KEY is configured, delivers
        via Resend REST API; otherwise simulates development delivery.
        Logs delivery outcome to communications.notification_logs.
        """
        self.last_error_category = None
        recipients = [to] if isinstance(to, str) else to
        sender_name = from_name or settings.email_from_name
        sender_address = from_email or settings.email_from_address

        status_str = "sent"
        error_cat: str | None = None

        # Re-check consent immediately before delivery and include the signed link.
        if include_newsletter_unsubscribe:
            if self._session is None:
                status_str = "failed"
                error_cat = "NEWSLETTER_SESSION_REQUIRED"
            else:
                subscriber_result = await self._session.execute(
                    select(NewsletterSubscriber).where(
                        NewsletterSubscriber.email == recipients[0],
                        NewsletterSubscriber.subscribed.is_(True),
                    )
                )
                newsletter_subscriber = subscriber_result.scalar_one_or_none()
                if newsletter_subscriber is None:
                    status_str = "failed"
                    error_cat = "NEWSLETTER_SUBSCRIPTION_INACTIVE"
                else:
                    try:
                        token = create_unsubscribe_token(newsletter_subscriber.id)
                        unsubscribe_url = (
                            f"{settings.site_url.rstrip('/')}/newsletter/unsubscribe?token={token}"
                        )
                        html_content = html_content.replace(
                            "</body>",
                            (
                                '<p style="margin:24px 0 0;font-size:11px;color:#6b7280;'
                                'text-align:center">You received this email because you '
                                "subscribed to the GilaniAI newsletter. "
                                f'<a href="{unsubscribe_url}" style="color:#C96A3D">'
                                "Unsubscribe</a></p></body>"
                            ),
                        )
                        plain_text = f"{plain_text or ''}\\n\\nUnsubscribe: {unsubscribe_url}"
                    except RuntimeError:
                        status_str = "failed"
                        error_cat = "NEWSLETTER_UNSUBSCRIBE_NOT_CONFIGURED"
                        logger.error(
                            "Newsletter email blocked: "
                            "NEWSLETTER_UNSUBSCRIBE_SECRET is not configured."
                        )

        if status_str == "sent" and settings.resend_api_key:
            payload: dict[str, object] = {
                "from": f"{sender_name} <{sender_address}>",
                "to": recipients,
                "subject": subject,
                "html": html_content,
            }
            if plain_text:
                payload["text"] = plain_text
            if reply_to:
                payload["reply_to"] = reply_to
            if attachments:
                payload["attachments"] = attachments

            headers = {
                "Authorization": f"Bearer {settings.resend_api_key}",
                "Content-Type": "application/json",
            }

            try:
                async with pooled_http_client() as client:
                    resp = await client.post(
                        settings.resend_api_url,
                        json=payload,
                        headers=headers,
                        timeout=10.0,
                    )
                    if resp.status_code >= 400:
                        logger.error(
                            "Resend API error: %d %s",
                            resp.status_code,
                            resp.text,
                        )
                        status_str = "failed"
                        error_cat = f"RESEND_HTTP_{resp.status_code}"
            except Exception as exc:
                logger.error("Failed to connect to email provider: %s", exc)
                status_str = "failed"
                error_cat = "PROVIDER_UNREACHABLE"
        elif status_str == "sent":
            # Never report a production email as sent when no provider is configured.
            if settings.environment.lower() in {"production", "prod"}:
                status_str = "failed"
                error_cat = "EMAIL_PROVIDER_NOT_CONFIGURED"
                logger.error("Email delivery skipped: RESEND_API_KEY is not configured.")
            else:
                # Development/Testing mock mode
                logger.info(
                    "[EmailService Mock] Simulated email to %s: %s",
                    recipients,
                    subject,
                )

        self.last_error_category = error_cat

        # Log delivery outcome in communications.notification_logs
        if self._session is not None:
            try:
                log_entry = NotificationLog(
                    id=uuid.uuid4(),
                    user_id=user_id,
                    channel="email",
                    status=status_str,
                    error_category=error_cat,
                    created_at=datetime.now(UTC),
                )
                self._session.add(log_entry)
                await self._session.flush()
            except Exception as exc:
                logger.warning("Could not persist notification log: %s", exc)

        return status_str == "sent"
