"""Regression tests for notification delivery transaction handling."""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from api.services.notification_service import NotificationService


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("delivery_result", "expected_sent", "expected_failed"),
    [(True, 1, 0), (False, 0, 1)],
)
async def test_weekly_digest_commits_delivery_log_and_counts_result(
    delivery_result: bool,
    expected_sent: int,
    expected_failed: int,
) -> None:
    user = MagicMock(id=uuid.uuid4(), email="learner@example.com")
    profile = MagicMock(display_name="Learner")
    user_settings = MagicMock(custom_preferences={"notificationsDigest": True})

    db = MagicMock()
    db.execute = AsyncMock(
        return_value=MagicMock(
            all=MagicMock(return_value=[(user, profile, user_settings)]),
        )
    )
    db.scalar = AsyncMock(side_effect=[3, 2])
    db.commit = AsyncMock()
    db.rollback = AsyncMock()

    service = NotificationService(db)
    service.email_service.send_email = AsyncMock(return_value=delivery_result)

    result = await service.dispatch_weekly_digest()

    assert result.sent == expected_sent
    assert result.failed == expected_failed
    assert result.total_eligible == 1
    db.commit.assert_awaited_once()
    db.rollback.assert_not_awaited()
