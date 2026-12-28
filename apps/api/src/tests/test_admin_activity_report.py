"""Tests for bounded admin activity reports."""

from __future__ import annotations

from datetime import UTC, date
from unittest.mock import AsyncMock, MagicMock

import pytest

from api.api.v1.admin import get_admin_activity_report


def _rows(*values):
    result = MagicMock()
    result.all.return_value = list(values)
    return result


@pytest.mark.asyncio
async def test_activity_report_aggregates_daily_metrics_and_pending_work():
    today = date.today()
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            _rows((today, 4)),  # registrations
            _rows((today, 5)),  # conversations
            _rows((today, 12)),  # messages
            _rows((today, 3)),  # quiz attempts
            _rows((today, 2)),  # completed study items
        ]
    )
    db.scalar = AsyncMock(side_effect=[6, 8])

    report = await get_admin_activity_report(days=7, db=db)

    assert report.period_days == 7
    assert len(report.daily) == 7
    assert report.totals.new_users == 4
    assert report.totals.conversations == 5
    assert report.totals.messages == 12
    assert report.totals.quiz_attempts == 3
    assert report.totals.completed_study_items == 2
    assert report.pending_teacher_applications == 6
    assert report.pending_school_memberships == 8
    assert db.execute.await_count == 5
    assert db.scalar.await_count == 2


@pytest.mark.asyncio
async def test_activity_report_rejects_days_outside_supported_range():
    db = MagicMock()
    with pytest.raises(Exception):
        await get_admin_activity_report(days=6, db=db)
    db.execute.assert_not_awaited()
