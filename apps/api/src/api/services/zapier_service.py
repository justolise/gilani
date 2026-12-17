"""
Zapier integration service.
Dispatches HMAC-SHA256 signed escalation webhooks to configured Zapier workflows.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import uuid
from datetime import UTC, datetime


from api.core.config import settings
from api.core.http_client import pooled_http_client

logger = logging.getLogger(__name__)


class ZapierService:
    """Dispatches webhook payloads to Zapier with optional HMAC-SHA256 signature."""

    def __init__(
        self,
        webhook_url: str | None = None,
        webhook_secret: str | None = None,
    ) -> None:
        self.webhook_url = (webhook_url or settings.zapier_webhook_url).strip()
        self.webhook_secret = (webhook_secret or settings.zapier_webhook_secret).strip()

    async def trigger_escalation_webhook(
        self,
        escalation_id: uuid.UUID | str,
        student_id: uuid.UUID | str,
        student_name: str,
        student_email: str,
        thread_id: uuid.UUID | str,
        thread_title: str,
        reason: str,
        escalated_message: str,
    ) -> bool:
        """Post escalation details to Zapier."""
        if not self.webhook_url:
            logger.info("Zapier webhook URL not configured; skipping webhook.")
            return False

        payload = {
            "escalation_id": str(escalation_id),
            "student_id": str(student_id),
            "student_name": student_name,
            "student_email": student_email,
            "thread_id": str(thread_id),
            "thread_title": thread_title,
            "reason": reason,
            "escalated_message": escalated_message,
            "created_at": datetime.now(UTC).isoformat(),
            "portal_link": f"{settings.app_url}/teacher/escalations",
        }

        body_str = json.dumps(payload, ensure_ascii=False)
        headers = {"Content-Type": "application/json"}

        if self.webhook_secret:
            sig = hmac.new(
                self.webhook_secret.encode("utf-8"),
                body_str.encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()
            headers["X-GilaniAI-Signature"] = f"sha256={sig}"

        try:
            async with pooled_http_client() as client:
                res = await client.post(
                    self.webhook_url,
                    headers=headers,
                    content=body_str,
                    timeout=10.0,
                )
                if res.is_success:
                    logger.info("Zapier escalation webhook posted successfully: %s", escalation_id)
                    return True
                logger.warning("Zapier webhook error HTTP %d: %s", res.status_code, res.text)
                return False
        except Exception as exc:
            logger.error("Exception sending Zapier webhook: %s", exc)
            return False
