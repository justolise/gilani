import uuid

from api.services.newsletter_service import (
    create_unsubscribe_token,
    verify_unsubscribe_token,
)


def test_newsletter_unsubscribe_token_round_trip(monkeypatch):
    monkeypatch.setattr("api.services.newsletter_service.settings.auth_jwt_secret", "test-secret")
    subscriber_id = uuid.uuid4()

    token = create_unsubscribe_token(subscriber_id, now=1_800_000_000)

    assert verify_unsubscribe_token(token, now=1_800_000_001) == subscriber_id


def test_newsletter_unsubscribe_token_rejects_tampering(monkeypatch):
    monkeypatch.setattr("api.services.newsletter_service.settings.auth_jwt_secret", "test-secret")
    token = create_unsubscribe_token(uuid.uuid4(), now=1_800_000_000)
    changed_token = token[:-1] + ("0" if token[-1] != "0" else "1")

    assert verify_unsubscribe_token(changed_token, now=1_800_000_001) is None


def test_newsletter_unsubscribe_token_rejects_expired_token(monkeypatch):
    monkeypatch.setattr("api.services.newsletter_service.settings.auth_jwt_secret", "test-secret")
    token = create_unsubscribe_token(uuid.uuid4(), now=1_800_000_000)

    assert verify_unsubscribe_token(
        token,
        now=1_800_000_000 + 10 * 365 * 24 * 60 * 60,
    ) is None


def test_newsletter_unsubscribe_token_requires_secret(monkeypatch):
    monkeypatch.setattr("api.services.newsletter_service.settings.auth_jwt_secret", "")

    try:
        create_unsubscribe_token(uuid.uuid4(), now=1_800_000_000)
    except RuntimeError as exc:
        assert "AUTH_JWT_SECRET" in str(exc)
    else:
        raise AssertionError("Token creation should fail without AUTH_JWT_SECRET")
