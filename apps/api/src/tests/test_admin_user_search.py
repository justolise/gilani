"""Admin API search and pagination contract tests."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.dialects import postgresql

from api.auth.guards import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db
from api.db.models.identity import User, UserProfile
from api.main import app


@pytest.mark.asyncio
async def test_admin_user_search_filters_rows_and_total_count():
    admin_id = uuid.uuid4()
    user_id = uuid.uuid4()
    now = datetime.now(UTC)
    admin = AuthenticatedPrincipal(
        user_id=admin_id,
        email="admin@gilaniai.site",
        roles=("admin",),
        status="active",
    )
    user = User(
        id=user_id,
        email="alice@example.test",
        status="active",
        created_at=now,
    )
    profile = UserProfile(
        user_id=user_id,
        display_name="Alice Kamau",
        curriculum="CBC",
        grade_level="Grade 8",
    )

    count_result = MagicMock()
    count_result.scalar.return_value = 1
    users_result = MagicMock()
    users_result.all.return_value = [(user, profile)]
    roles_result = MagicMock()
    roles_result.all.return_value = [(user_id, "student")]
    conversations_result = MagicMock()
    conversations_result.all.return_value = [(user_id, 3)]
    plans_result = MagicMock()
    plans_result.all.return_value = [(user_id, "pro", None)]

    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            count_result,
            users_result,
            roles_result,
            conversations_result,
            plans_result,
        ]
    )
    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_current_principal] = lambda: admin
    app.dependency_overrides[get_db] = lambda: db

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            response = await client.get(
                "/v1/admin/users",
                params={"search": "Alice", "limit": 25, "offset": 0},
            )

        assert response.status_code == 200
        payload = response.json()
        assert payload["total"] == 1
        assert len(payload["users"]) == 1
        assert payload["users"][0]["email"] == "alice@example.test"
        assert payload["users"][0]["display_name"] == "Alice Kamau"

        statements = [call.args[0] for call in db.execute.await_args_list]
        for statement in statements[:2]:
            sql = str(statement.compile(dialect=postgresql.dialect())).upper()
            assert "ILIKE" in sql
            assert "ALICE" not in sql
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)
