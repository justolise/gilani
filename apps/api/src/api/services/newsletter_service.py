"""Signed newsletter unsubscribe tokens."""

from __future__ import annotations

import hashlib
import hmac
import time
import uuid

from api.core.config import settings

TOKEN_MAX_AGE_SECONDS = 10 * 365 * 24 * 60 * 60


def create_unsubscribe_token(subscriber_id: uuid.UUID, *, now: int | None = None) -> str:
    """Create a URL-safe token bound to a subscriber ID and expiry."""
    if not settings.auth_jwt_secret:
        raise RuntimeError("AUTH_JWT_SECRET is required for newsletter unsubscribe links.")

    expires_at = (now if now is not None else int(time.time())) + TOKEN_MAX_AGE_SECONDS
    message = f"{subscriber_id}.{expires_at}"
    signature = hmac.new(
        settings.auth_jwt_secret.encode("utf-8"),
        message.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"{message}.{signature}"


def verify_unsubscribe_token(token: str, *, now: int | None = None) -> uuid.UUID | None:
    """Return the subscriber ID only when the signature and expiry are valid."""
    if not settings.auth_jwt_secret:
        return None

    try:
        subscriber_raw, expiry_raw, supplied_signature = token.split(".", 2)
        subscriber_id = uuid.UUID(subscriber_raw)
        expires_at = int(expiry_raw)
    except (ValueError, AttributeError):
        return None

    current_time = now if now is not None else int(time.time())
    if expires_at <= current_time or expires_at > current_time + TOKEN_MAX_AGE_SECONDS:
        return None

    message = f"{subscriber_id}.{expires_at}"
    expected_signature = hmac.new(
        settings.auth_jwt_secret.encode("utf-8"),
        message.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(supplied_signature, expected_signature):
        return None

    return subscriber_id
