import uuid

import pytest

from api.services.newsletter_service import (
    create_unsubscribe_token,
    verify_unsubscribe_token,
)


def test_newsletter_unsubscribe_token_round_trip(monkeypatch):
    monkeypatch.setattr(
        "api.services.newsletter_service.settings.newsletter_unsubscribe_secret",
        "test-secret",
    )
    subscriber_id = uuid.uuid4()

    token = create_unsubscribe_token(subscriber_id, now=1_800_000_000)

    assert verify_unsubscribe_token(token, now=1_800_000_001) == subscriber_id


def test_newsletter_unsubscribe_token_rejects_tampering(monkeypatch):
    monkeypatch.setattr(
        "api.services.newsletter_service.settings.newsletter_unsubscribe_secret",
        "test-secret",
    )
    token = create_unsubscribe_token(uuid.uuid4(), now=1_800_000_000)
    changed_token = token[:-1] + ("0" if token[-1] != "0" else "1")

    assert verify_unsubscribe_token(changed_token, now=1_800_000_001) is None


def test_newsletter_unsubscribe_token_rejects_expired_token(monkeypatch):
    monkeypatch.setattr(
        "api.services.newsletter_service.settings.newsletter_unsubscribe_secret",
        "test-secret",
    )
    token = create_unsubscribe_token(uuid.uuid4(), now=1_800_000_000)

    assert (
        verify_unsubscribe_token(
            token,
            now=1_800_000_000 + 10 * 365 * 24 * 60 * 60,
        )
        is None
    )


def test_newsletter_unsubscribe_token_requires_secret(monkeypatch):
    monkeypatch.setattr(
        "api.services.newsletter_service.settings.newsletter_unsubscribe_secret",
        "",
    )

    with pytest.raises(RuntimeError, match="NEWSLETTER_UNSUBSCRIBE_SECRET"):
        create_unsubscribe_token(uuid.uuid4(), now=1_800_000_000)


def test_newsletter_unsubscribe_accepts_legacy_auth_secret(monkeypatch):
    monkeypatch.setattr(
        "api.services.newsletter_service.settings.newsletter_unsubscribe_secret",
        "new-newsletter-secret",
    )
    monkeypatch.setattr(
        "api.services.newsletter_service.settings.auth_jwt_secret",
        "legacy-auth-secret",
    )

    subscriber_id = uuid.uuid4()
    expires_at = 1_800_000_000 + 10 * 365 * 24 * 60 * 60
    message = f"{subscriber_id}.{expires_at}"

    import hashlib
    import hmac

    signature = hmac.new(
        b"legacy-auth-secret",
        message.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    legacy_token = f"{message}.{signature}"

    assert (
        verify_unsubscribe_token(
            legacy_token,
            now=1_800_000_001,
        )
        == subscriber_id
    )
