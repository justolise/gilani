"""Admin authorization and API contract tests for the AI model registry."""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from api.auth.guards import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db
from api.main import app
from api.services.ai_model_registry_service import AIModelRegistryService


def _principal(role: str) -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email=f"{role}@gilaniai.site",
        roles=(role,),
        status="active",
    )


@pytest.mark.asyncio
async def test_ai_model_registry_requires_authentication() -> None:
    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides.clear()
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            response = await client.get("/v1/admin/ai/models")
        assert response.status_code == 401
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["student", "teacher"])
async def test_non_admin_cannot_read_ai_model_registry(role: str) -> None:
    principal = _principal(role)
    db = MagicMock()
    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_current_principal] = lambda: principal
    app.dependency_overrides[get_db] = lambda: db
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            response = await client.get("/v1/admin/ai/models")
        assert response.status_code == 403
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)


@pytest.mark.asyncio
async def test_admin_can_read_ai_model_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    principal = _principal("admin")
    db = MagicMock()
    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_current_principal] = lambda: principal
    app.dependency_overrides[get_db] = lambda: db
    list_models = AsyncMock(return_value=([], 0))
    monkeypatch.setattr(AIModelRegistryService, "list_models", list_models)
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            response = await client.get("/v1/admin/ai/models")
        assert response.status_code == 200
        assert response.json() == {"items": [], "total": 0}
        list_models.assert_awaited_once()
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)


@pytest.mark.asyncio
async def test_legacy_billing_model_list_uses_shared_registry_service(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    principal = _principal("admin")
    db = MagicMock()
    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_current_principal] = lambda: principal
    app.dependency_overrides[get_db] = lambda: db
    list_models = AsyncMock(return_value=([], 0))
    monkeypatch.setattr(AIModelRegistryService, "list_models", list_models)
    monkeypatch.setattr(
        "api.api.v1.admin_ai_billing.set_rls_user_context",
        AsyncMock(),
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            response = await client.get("/v1/admin/ai-billing/models")
        assert response.status_code == 200
        assert response.json() == []
        list_models.assert_awaited_once()
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)
