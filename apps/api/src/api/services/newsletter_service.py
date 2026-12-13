"""Signed newsletter unsubscribe tokens."""

from __future__ import annotations

import hashlib
import hmac
import time
import uuid

from api.core.config import settings

TOKEN_MAX_AGE_SECONDS = 10 * 365 * 24 * 60 * 60


def _sign(message: str, secret: str) -> str:
    return hmac.new(
        secret.encode("utf-8"),
        message.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def create_unsubscribe_token(
    subscriber_id: uuid.UUID,
    *,
    now: int | None = None,
) -> str:
    """Create an unsubscribe token using the dedicated newsletter secret."""
    secret = settings.newsletter_unsubscribe_secret

    if not secret:
        raise RuntimeError(
            "NEWSLETTER_UNSUBSCRIBE_SECRET is required for newsletter unsubscribe links."
        )

    expires_at = (now if now is not None else int(time.time())) + TOKEN_MAX_AGE_SECONDS

    message = f"{subscriber_id}.{expires_at}"
    signature = _sign(message, secret)

    return f"{message}.{signature}"


def verify_unsubscribe_token(
    token: str,
    *,
    now: int | None = None,
) -> uuid.UUID | None:
    """Verify a token using the new secret or the legacy authentication secret."""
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

    # New tokens use the dedicated newsletter secret.
    # AUTH_JWT_SECRET is retained only for legacy token verification.
    verification_secrets = [
        settings.newsletter_unsubscribe_secret,
        settings.auth_jwt_secret,
    ]

    for secret in verification_secrets:
        if secret and hmac.compare_digest(
            supplied_signature,
            _sign(message, secret),
        ):
            return subscriber_id

    return None
