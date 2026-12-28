"""Admin notification delivery health endpoint tests."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from api.auth.guards import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db
from api.main import app


@pytest.mark.asyncio
async def test_admin_notification_health_returns_aggregate_delivery_metrics():
    admin = AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email="admin@example.test",
        roles=("admin",),
        status="active",
    )
    oldest_pending = datetime.now(UTC)
    last_failure = datetime.now(UTC)
    db = MagicMock()
    db.scalar = AsyncMock(
        side_effect=[5, 2, 1, oldest_pending, 18, 3, last_failure]
    )
    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_current_principal] = lambda: admin
    app.dependency_overrides[get_db] = lambda: db

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            response = await client.get("/v1/admin/notification-health")
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)

    assert response.status_code == 200
    payload = response.json()
    assert payload["pending_outbox_events"] == 5
    assert payload["due_outbox_events"] == 2
    assert payload["failed_outbox_events"] == 1
    assert payload["processed_outbox_events_24h"] == 18
    assert payload["failed_email_deliveries_24h"] == 3
    assert payload["oldest_pending_at"] is not None
    assert payload["last_email_failure_at"] is not None
    assert db.scalar.await_count == 7
