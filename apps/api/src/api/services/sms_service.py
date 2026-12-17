"""
SMS dispatch service via Africa's Talking API.
Provides robust international phone normalization (+254) and structured logging.
"""

from __future__ import annotations

import logging
from urllib.parse import urlencode


from api.core.config import settings
from api.core.http_client import pooled_http_client

logger = logging.getLogger(__name__)


class SMSService:
    """Async SMS service using Africa's Talking Gateway."""

    def __init__(
        self,
        api_key: str | None = None,
        username: str | None = None,
    ) -> None:
        self.api_key = (api_key or settings.at_api_key).strip()
        self.username = (username or settings.at_username).strip() or "sandbox"
        self.base_url = (
            "https://api.sandbox.africastalking.com/version1"
            if self.username == "sandbox"
            else "https://api.africastalking.com/version1"
        )

    def normalize_phone(self, phone: str) -> str:
        """Normalize Kenyan/international phone number to +254... format."""
        cleaned = phone.strip().replace(" ", "").replace("-", "")
        if cleaned.startswith("+"):
            return cleaned
        if cleaned.startswith("0"):
            return f"+254{cleaned[1:]}"
        if cleaned.startswith("254"):
            return f"+{cleaned}"
        return f"+254{cleaned}"

    async def send_sms(self, phone: str, message: str) -> bool:
        """Send an SMS notification to the recipient."""
        if not self.api_key:
            logger.info(
                "Africa's Talking API key not configured; skipping SMS delivery to %s",
                phone,
            )
            return False

        normalized = self.normalize_phone(phone)
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
            "apiKey": self.api_key,
        }
        body_data = {
            "username": self.username,
            "to": normalized,
            "message": message,
        }

        try:
            async with pooled_http_client() as client:
                res = await client.post(
                    f"{self.base_url}/messaging",
                    headers=headers,
                    content=urlencode(body_data),
                    timeout=10.0,
                )
                if res.status_code != 200 and res.status_code != 201:
                    logger.warning(
                        "Africa's Talking returned HTTP %d: %s",
                        res.status_code,
                        res.text,
                    )
                    return False

                data = res.json()
                recipients = data.get("SMSMessageData", {}).get("Recipients", [])
                if recipients and recipients[0].get("status") == "Success":
                    logger.info(
                        "SMS delivered successfully to %s: %s",
                        normalized,
                        recipients[0].get("messageId"),
                    )
                    return True
                logger.warning("SMS delivery failed: %s", data)
                return False
        except Exception as exc:
            logger.error("Exception during Africa's Talking SMS dispatch: %s", exc)
            return False
