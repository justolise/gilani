from datetime import UTC, datetime, timedelta

from api.services.revision_service import is_review_due, next_review_interval


def test_revision_is_due_only_at_or_after_its_scheduled_time() -> None:
    now = datetime.now(UTC)
    assert is_review_due(now, now) is True
    assert is_review_due(now - timedelta(seconds=1), now) is True
    assert is_review_due(now + timedelta(seconds=1), now) is False


def test_failed_review_resets_topic_to_one_day() -> None:
    assert next_review_interval(4, 69.9) == (1, 0)


def test_successful_reviews_advance_through_spaced_intervals() -> None:
    assert next_review_interval(0, 70) == (1, 1)
    assert next_review_interval(1, 85) == (3, 2)
    assert next_review_interval(2, 90) == (7, 3)
    assert next_review_interval(3, 100) == (14, 4)
    assert next_review_interval(4, 100) == (30, 5)


def test_interval_stays_at_thirty_days_after_mastery_stage() -> None:
    assert next_review_interval(9, 100) == (30, 10)
