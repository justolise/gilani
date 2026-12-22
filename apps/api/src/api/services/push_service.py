"""Best-effort Web Push notification helper using VAPID and pywebpush."""

from __future__ import annotations

import asyncio
import base64
import ipaddress
import json
import logging
from typing import Any
from urllib.parse import urlsplit

from api.core.config import settings

logger = logging.getLogger(__name__)


_ALLOWED_PUSH_HOSTS = {
    "fcm.googleapis.com",
    "updates.push.services.mozilla.com",
    "web.push.apple.com",
}


def validate_push_subscription(subscription_info: dict[str, Any]) -> dict[str, Any]:
    """Validate a browser push endpoint before persisting or making an outbound request."""
    if not isinstance(subscription_info, dict):
        raise ValueError("Push subscription must be an object.")

    endpoint = subscription_info.get("endpoint")
    if (
        not isinstance(endpoint, str)
        or len(endpoint) > 2048
        or any(ord(char) < 32 or ord(char) == 127 for char in endpoint)
        or "\\" in endpoint
    ):
        raise ValueError("Push subscription endpoint is invalid.")

    try:
        parsed = urlsplit(endpoint)
        hostname = (parsed.hostname or "").lower().rstrip(".")
        port = parsed.port
    except ValueError as exc:
        raise ValueError("Push subscription endpoint is invalid.") from exc

    if (
        parsed.scheme != "https"
        or not hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
        or port not in (None, 443)
    ):
        raise ValueError("Push subscription endpoint must be a valid HTTPS URL.")

    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        pass
    else:
        raise ValueError("Push subscription endpoint cannot use an IP address.")

    allowed_host = hostname in _ALLOWED_PUSH_HOSTS or hostname.endswith(
        (".push.services.mozilla.com", ".notify.windows.com")
    )
    if not allowed_host:
        raise ValueError("Push subscription endpoint is not a supported push provider.")

    keys = subscription_info.get("keys")
    if not isinstance(keys, dict):
        raise ValueError("Push subscription keys are missing.")

    p256dh = keys.get("p256dh")
    auth = keys.get("auth")
    if not isinstance(p256dh, str) or not isinstance(auth, str):
        raise ValueError("Push subscription keys are invalid.")

    try:
        decoded_p256dh = base64.b64decode(
            p256dh + "=" * (-len(p256dh) % 4),
            altchars=b"-_",
            validate=True,
        )
        decoded_auth = base64.b64decode(
            auth + "=" * (-len(auth) % 4),
            altchars=b"-_",
            validate=True,
        )
    except Exception as exc:
        raise ValueError("Push subscription keys are not valid base64url values.") from exc

    if len(decoded_p256dh) != 65 or decoded_p256dh[:1] != b"\x04" or len(decoded_auth) != 16:
        raise ValueError("Push subscription keys have invalid lengths.")

    validated = {
        "endpoint": endpoint,
        "keys": {"p256dh": p256dh, "auth": auth},
    }
    if "expirationTime" in subscription_info:
        validated["expirationTime"] = subscription_info["expirationTime"]
    return validated


async def send_web_push_detailed(
    subscription_info: dict[str, Any] | None,
    *,
    title: str,
    body: str,
    url: str | None = None,
) -> tuple[bool, str | None]:
    """Send Web Push and return a safe diagnostic category on failure."""
    if not subscription_info:
        return False, "PUSH_SUBSCRIPTION_INVALID"
    try:
        subscription_info = validate_push_subscription(subscription_info)
    except ValueError:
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
