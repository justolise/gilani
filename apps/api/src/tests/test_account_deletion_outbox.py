"""Tests for durable account-deletion outbox processing."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from api.db.models.commerce import OutboxEvent
from api.db.models.identity import AccountDeletionRequest, User
from api.jobs.tasks.outbox_worker import process_outbox_events
from api.services.settings_service import SettingsService

pytestmark = pytest.mark.usefixtures("allow_mock_outbox_worker_role")


def _pending_deletion_event(user_id: uuid.UUID) -> OutboxEvent:
    return OutboxEvent(
        id=uuid.uuid4(),
        event_type="account.deletion.execute",
        payload={"user_id": str(user_id)},
        status="pending",
        attempts=0,
        next_attempt_at=None,
        processed_at=None,
        created_at=datetime.now(UTC),
    )


def _deletion_request(event: OutboxEvent, user_id: uuid.UUID) -> AccountDeletionRequest:
    return AccountDeletionRequest(
        id=uuid.uuid4(),
        user_id=user_id,
        outbox_event_id=event.id,
        idempotency_key=f"test:{event.id}",
        status="queued",
    )


@pytest.mark.asyncio
async def test_worker_finalizes_owner_confirmed_deletion():
    user_id = uuid.uuid4()
    event = _pending_deletion_event(user_id)
    user = User(id=user_id, email="learner@example.com", status="deletion_pending")
    result = MagicMock()
    result.scalars.return_value.all.return_value = [event]
    session = AsyncMock()
    session.execute = AsyncMock(return_value=result)
    session.add = MagicMock()
    deletion_request = _deletion_request(event, user_id)
    session.scalar = AsyncMock(side_effect=[deletion_request, user])
    session.commit = AsyncMock()

    with patch.object(
        SettingsService,
        "confirm_delete_account",
        new_callable=AsyncMock,
    ) as finalize:
        processed = await process_outbox_events(session)

    assert processed == 1
    assert event.status == "processed"
    assert event.processed_at is not None
    assert event.processing_stage == "completed"
    assert event.last_error_category is None
    finalize.assert_awaited_once()
    awaited = finalize.await_args
    assert awaited is not None
    args, kwargs = awaited
    assert args[0].user_id == user_id
    assert kwargs == {"otp_preverified": True, "commit": False}
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_worker_retries_provider_failure_without_dead_lettering_deletion():
    user_id = uuid.uuid4()
    event = _pending_deletion_event(user_id)
    user = User(id=user_id, email="learner@example.com", status="deletion_pending")
    result = MagicMock()
    result.scalars.return_value.all.return_value = [event]
    session = AsyncMock()
    session.execute = AsyncMock(return_value=result)
    session.add = MagicMock()
    deletion_request = _deletion_request(event, user_id)
    session.scalar = AsyncMock(side_effect=[deletion_request, user, deletion_request])
    session.commit = AsyncMock()

    with patch.object(
        SettingsService,
        "confirm_delete_account",
        new_callable=AsyncMock,
        side_effect=RuntimeError("storage provider unavailable"),
    ):
        processed = await process_outbox_events(session)

    assert processed == 0
    assert event.attempts == 1
    assert event.status == "pending"
    assert event.next_attempt_at is not None
    assert event.processing_stage == "retry_wait"
    assert event.last_error_category == "RuntimeError"
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_worker_queues_one_private_admin_alert_after_repeated_deletion_failures():
    user_id = uuid.uuid4()
    event = _pending_deletion_event(user_id)
    event.attempts = 2
    user = User(id=user_id, email="learner@example.com", status="deletion_pending")
    result = MagicMock()
    result.scalars.return_value.all.return_value = [event]
    session = AsyncMock()
    session.execute = AsyncMock(return_value=result)
    session.add = MagicMock()
    deletion_request = _deletion_request(event, user_id)
    session.scalar = AsyncMock(side_effect=[deletion_request, user, deletion_request])
    session.commit = AsyncMock()

    with patch.object(
        SettingsService,
        "confirm_delete_account",
        new_callable=AsyncMock,
        side_effect=RuntimeError("private provider response must not be copied"),
    ):
        processed = await process_outbox_events(session)

    assert processed == 0
    assert event.attempts == 3
    assert event.status == "pending"
    assert event.payload["stalled_alert_queued"] is True
    alerts = [
        call.args[0]
        for call in session.add.call_args_list
        if call.args and isinstance(call.args[0], OutboxEvent)
    ]
    assert len(alerts) == 1
    alert = alerts[0]
    assert alert.event_type == "admin.account_deletion.stalled"
    assert alert.payload == {
        "deletion_event_id": str(event.id),
        "attempts": 3,
        "stage": "retry_wait",
        "error_category": "RuntimeError",
    }
    assert "learner@example.com" not in str(alert.payload)
    assert "private provider response" not in str(alert.payload)
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_worker_does_not_queue_duplicate_deletion_stall_alert():
    user_id = uuid.uuid4()
    event = _pending_deletion_event(user_id)
    event.attempts = 4
    event.payload["stalled_alert_queued"] = True
    user = User(id=user_id, email="learner@example.com", status="deletion_pending")
    result = MagicMock()
    result.scalars.return_value.all.return_value = [event]
    session = AsyncMock()
    session.execute = AsyncMock(return_value=result)
    session.add = MagicMock()
    deletion_request = _deletion_request(event, user_id)
    session.scalar = AsyncMock(side_effect=[deletion_request, user, deletion_request])
    session.commit = AsyncMock()

    with patch.object(
        SettingsService,
        "confirm_delete_account",
        new_callable=AsyncMock,
        side_effect=RuntimeError("provider unavailable"),
    ):
        processed = await process_outbox_events(session)

    assert processed == 0
    assert event.attempts == 5
    assert event.payload["stalled_alert_queued"] is True
    assert not any(
        call.args and isinstance(call.args[0], OutboxEvent) for call in session.add.call_args_list
    )
