"""Unit tests for revision reminder preferences and retry policy."""

from api.jobs.tasks.revision_reminders import (
    has_push_subscription,
    retry_delay_minutes,
    revision_reminders_enabled,
)


def test_revision_reminders_are_enabled_by_default() -> None:
    assert revision_reminders_enabled({}) is True
    assert revision_reminders_enabled(None) is True


def test_explicit_preference_disables_revision_reminders() -> None:
    assert revision_reminders_enabled({"revisionReminders": False}) is False
    assert revision_reminders_enabled({"revisionReminders": True}) is True


def test_browser_push_requires_a_saved_endpoint() -> None:
    assert has_push_subscription({"push_subscription": {"endpoint": "https://push.test"}})
    assert not has_push_subscription({})
    assert not has_push_subscription({"push_subscription": {"keys": {}}})


def test_push_retries_use_bounded_exponential_backoff() -> None:
    assert retry_delay_minutes(1) == 5
    assert retry_delay_minutes(2) == 10
    assert retry_delay_minutes(3) == 20
    assert retry_delay_minutes(5) == 80
    assert retry_delay_minutes(20) == 360
