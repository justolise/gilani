"""Best-effort Web Push notification helper using VAPID and pywebpush."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from api.core.config import settings

logger = logging.getLogger(__name__)


async def send_web_push(
    subscription_info: dict[str, Any] | None,
    *,
    title: str,
    body: str,
    url: str | None = None,
) -> bool:
    """Send a browser Web Push notification if VAPID keys and pywebpush are configured."""
    if not subscription_info or not settings.vapid_private_key:
        return False

    try:
        from pywebpush import webpush  # type: ignore[import-untyped]
    except ImportError:
        logger.debug("pywebpush not installed; skipping web push delivery.")
        return False

    payload = json.dumps(
        {
            "title": title,
            "body": body,
            "url": url or "/app",
        }
    )
    vapid_claims: dict[str, str | int] = {
        "sub": settings.vapid_subject or "mailto:noreply@gilaniai.site"
    }

    try:
        await asyncio.to_thread(
            webpush,
            subscription_info=subscription_info,
            data=payload,
            vapid_private_key=settings.vapid_private_key,
            vapid_claims=vapid_claims,
        )
        return True
    except Exception as exc:
        logger.warning("Web push delivery failed: %s", exc)
        return False
