"""Security regression tests for Web Push subscription validation."""

from __future__ import annotations

import base64

import pytest

from api.services.push_service import validate_push_subscription


def _b64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _subscription(endpoint: str = "https://fcm.googleapis.com/fcm/send/test") -> dict:
    return {
        "endpoint": endpoint,
        "keys": {
            "p256dh": _b64url(b"\x04" + b"p" * 64),
            "auth": _b64url(b"a" * 16),
        },
    }


def test_valid_fcm_subscription_is_normalized():
    subscription = _subscription()

    validated = validate_push_subscription(subscription)

    assert validated["endpoint"] == subscription["endpoint"]
    assert set(validated["keys"]) == {"p256dh", "auth"}


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://fcm.googleapis.com/fcm/send/test",
        "https://127.0.0.1/fcm/send/test",
        "https://localhost/fcm/send/test",
        "https://attacker.example/fcm/send/test",
        "https://user@fcm.googleapis.com/fcm/send/test",
        "https://fcm.googleapis.com:8443/fcm/send/test",
        "https://fcm.googleapis.com.evil.example/fcm/send/test",
    ],
)
def test_untrusted_push_endpoints_are_rejected(endpoint: str):
    with pytest.raises(ValueError):
        validate_push_subscription(_subscription(endpoint))


def test_invalid_push_key_lengths_are_rejected():
    subscription = _subscription()
    subscription["keys"]["auth"] = _b64url(b"short")

    with pytest.raises(ValueError, match="invalid lengths"):
        validate_push_subscription(subscription)


def test_missing_push_keys_are_rejected():
    with pytest.raises(ValueError, match="keys are missing"):
        validate_push_subscription({"endpoint": "https://fcm.googleapis.com/fcm/send/test"})
