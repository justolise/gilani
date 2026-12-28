"""Worker tests for stale AI credit reservation reconciliation."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from api.jobs import worker


class FakeSession:
    def __init__(self, results: list[object]) -> None:
        self.execute = AsyncMock(side_effect=results)
        self.commit = AsyncMock()
        self.add = MagicMock()

    async def __aenter__(self) -> FakeSession:
        return self

    async def __aexit__(self, *_: object) -> None:
        return None


@pytest.mark.asyncio
async def test_reconciliation_settles_expired_reservations_from_recorded_usage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reservation_id = uuid.uuid4()
    user_id = uuid.uuid4()
    operation_id = uuid.uuid4()
    candidate = SimpleNamespace(
        id=reservation_id,
        user_id=user_id,
        operation_id=operation_id,
    )
    reservation = SimpleNamespace(
        id=reservation_id,
        user_id=user_id,
        operation_id=operation_id,
        status="reserved",
        expires_at=datetime.now(UTC) - timedelta(minutes=30),
        reserved_credits=80,
    )
    scan_result = MagicMock()
    scan_result.all.return_value = [candidate]
    reservation_result = MagicMock()
    reservation_result.scalar_one_or_none.return_value = reservation
    usage_result = MagicMock()
    usage_result.scalar_one.return_value = 2
    scan_session = FakeSession([scan_result])
    user_session = FakeSession([reservation_result, usage_result])
    sessions = iter([scan_session, user_session])
    factory = MagicMock(side_effect=lambda: next(sessions))
    set_service_context = AsyncMock()
    set_user_context = AsyncMock()

    class FakeBillingService:
        def __init__(self, _session: FakeSession) -> None:
            self.settle_from_usage = AsyncMock(
                return_value=SimpleNamespace(status="settled")
            )

    monkeypatch.setattr(worker, "async_session_factory", factory)
    monkeypatch.setattr(worker, "set_rls_service_context", set_service_context)
    monkeypatch.setattr(worker, "set_rls_user_context", set_user_context)
    monkeypatch.setattr(worker, "AICreditBillingService", FakeBillingService)

    reconciled = await worker.reconcile_expired_ai_reservations({})

    assert reconciled == 1
    set_service_context.assert_awaited_once_with(
        scan_session, "billing_reconciliation"
    )
    set_user_context.assert_awaited_once_with(user_session, user_id)
    user_session.add.assert_called_once()
    user_session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_reconciliation_holds_expired_reservation_when_usage_is_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reservation_id = uuid.uuid4()
    user_id = uuid.uuid4()
    operation_id = uuid.uuid4()
    candidate = SimpleNamespace(
        id=reservation_id,
        user_id=user_id,
        operation_id=operation_id,
    )
    reservation = SimpleNamespace(
        id=reservation_id,
        user_id=user_id,
        operation_id=operation_id,
        status="reserved",
        expires_at=datetime.now(UTC) - timedelta(minutes=30),
        reserved_credits=80,
    )
    scan_result = MagicMock()
    scan_result.all.return_value = [candidate]
    reservation_result = MagicMock()
    reservation_result.scalar_one_or_none.return_value = reservation
    usage_result = MagicMock()
    usage_result.scalar_one.return_value = 0
    scan_session = FakeSession([scan_result])
    user_session = FakeSession([reservation_result, usage_result])
    sessions = iter([scan_session, user_session])
    factory = MagicMock(side_effect=lambda: next(sessions))
    set_service_context = AsyncMock()
    set_user_context = AsyncMock()

    class FakeBillingService:
        def __init__(self, _session: FakeSession) -> None:
            self.settle_from_usage = AsyncMock(
                return_value=SimpleNamespace(status="needs_review")
            )

    monkeypatch.setattr(worker, "async_session_factory", factory)
    monkeypatch.setattr(worker, "set_rls_service_context", set_service_context)
    monkeypatch.setattr(worker, "set_rls_user_context", set_user_context)
    monkeypatch.setattr(worker, "AICreditBillingService", FakeBillingService)

    reconciled = await worker.reconcile_expired_ai_reservations({})

    assert reconciled == 1
    user_session.add.assert_called_once()
    user_session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_reconciliation_returns_zero_when_no_expired_reservations_exist(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scan_result = MagicMock()
    scan_result.all.return_value = []
    scan_session = FakeSession([scan_result])
    factory = MagicMock(return_value=scan_session)
    set_service_context = AsyncMock()

    monkeypatch.setattr(worker, "async_session_factory", factory)
    monkeypatch.setattr(worker, "set_rls_service_context", set_service_context)

    reconciled = await worker.reconcile_expired_ai_reservations({})

    assert reconciled == 0
    set_service_context.assert_awaited_once_with(
        scan_session, "billing_reconciliation"
    )
    scan_session.commit.assert_awaited_once()
