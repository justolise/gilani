"""Best-effort Web Push notification helper using VAPID and pywebpush."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from api.core.config import settings

logger = logging.getLogger(__name__)


async def send_web_push_detailed(
    subscription_info: dict[str, Any] | None,
    *,
    title: str,
    body: str,
    url: str | None = None,
) -> tuple[bool, str | None]:
    """Send Web Push and return a safe diagnostic category on failure."""
    if not subscription_info or not subscription_info.get("endpoint"):
        return False, "PUSH_SUBSCRIPTION_INVALID"
    if not settings.vapid_public_key or not settings.vapid_private_key:
        logger.error("Web Push is not configured: VAPID public/private key is missing.")
        return False, "PUSH_VAPID_NOT_CONFIGURED"

    try:
        from pywebpush import WebPushException, webpush  # type: ignore[import-untyped]
    except ImportError:
        logger.error("pywebpush is not installed; Web Push delivery is unavailable.")
        return False, "PUSH_LIBRARY_MISSING"

    payload = json.dumps({"title": title, "body": body, "url": url or "/app"})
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
        return True, None
    except WebPushException as exc:
        response = getattr(exc, "response", None)
        status_code = getattr(response, "status_code", None)
        if status_code in (404, 410):
            category = "PUSH_SUBSCRIPTION_EXPIRED"
        elif status_code in (401, 403):
            category = "PUSH_VAPID_AUTH_FAILED"
        elif status_code == 429:
            category = "PUSH_PROVIDER_RATE_LIMITED"
        else:
            category = "PUSH_PROVIDER_REJECTED"
        logger.warning("Web Push provider rejected delivery (%s): %s", status_code, exc)
        return False, category
    except Exception:
        logger.exception("Unexpected Web Push delivery error.")
        return False, "PUSH_DELIVERY_ERROR"


async def send_web_push(
    subscription_info: dict[str, Any] | None,
    *,
    title: str,
    body: str,
    url: str | None = None,
) -> bool:
    """Backward-compatible boolean Web Push delivery helper."""
    delivered, _error_category = await send_web_push_detailed(
        subscription_info, title=title, body=body, url=url
    )
    return delivered
