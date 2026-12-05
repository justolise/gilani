"""
Unit tests for GET /v1/me and PATCH /v1/me.

All DB and auth calls are mocked — these tests validate route behaviour,
response shapes, auth enforcement, and error envelope formatting.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.provisioning import AuthenticatedPrincipal
from api.core.errors import NotFoundError
from api.main import app
from api.schemas.identity import MeResponse

# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

USER_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")
_NOW = datetime.now(UTC)

_PRINCIPAL = AuthenticatedPrincipal(
    user_id=USER_ID,
    email="test@gilaniai.com",
    roles=("student",),
    status="active",
)

_ME_RESPONSE = MeResponse(
    user_id=USER_ID,
    email="test@gilaniai.com",
    status="active",
    roles=["student"],
    display_name="Test Student",
    curriculum="A-Level",
    grade_level="Year 12",
    onboarding_completed=True,
    preferences={"theme": "dark"},
    created_at=_NOW,
)


def _make_client(override_principal: AuthenticatedPrincipal | None = _PRINCIPAL) -> TestClient:
    """Create a TestClient with optional auth principal override."""
    from api.auth.dependencies import get_current_principal
    from api.core.dependencies import get_db

    async def _stub_db():
        session = MagicMock(spec=AsyncSession)
        session.commit = AsyncMock()
        session.flush = AsyncMock()
        session.add = MagicMock()
        yield session

    overrides: dict = {get_db: _stub_db}
    if override_principal is not None:
        overrides[get_current_principal] = lambda: override_principal

    app.dependency_overrides = overrides
    client = TestClient(app, raise_server_exceptions=False)
    return client


# ---------------------------------------------------------------------------
# GET /v1/me
# ---------------------------------------------------------------------------


class TestGetMe:
    def test_returns_200_with_me_shape(self):
        """GET /v1/me returns 200 with the MeResponse JSON shape."""
        client = _make_client()
        with patch(
            "api.api.v1.me.IdentityService.get_me",
            new_callable=AsyncMock,
            return_value=_ME_RESPONSE,
        ):
            resp = client.get("/v1/me", headers={"Authorization": "Bearer fake-token"})

        assert resp.status_code == 200
        body = resp.json()
        assert body["user_id"] == str(USER_ID)
        assert body["email"] == "test@gilaniai.com"
        assert body["status"] == "active"
        assert body["roles"] == ["student"]
        assert body["display_name"] == "Test Student"
        assert body["onboarding_completed"] is True

    def test_requires_auth_no_token(self):
        """GET /v1/me without a bearer token returns 401 with error envelope."""
        from api.core.dependencies import get_db

        # Remove the principal override so the real dependency raises 401
        async def _stub_db():
            session = MagicMock(spec=AsyncSession)
            yield session

        app.dependency_overrides = {get_db: _stub_db}
        client = TestClient(app, raise_server_exceptions=False)

        resp = client.get("/v1/me")

        # Reset to avoid leaking state between tests
        app.dependency_overrides = {}

        assert resp.status_code == 401
        body = resp.json()
        assert "error" in body
        assert body["error"]["code"] == "UNAUTHORIZED"

    def test_user_not_found_returns_404_envelope(self):
        """GET /v1/me raises NotFoundError → 404 with standard error envelope."""
        client = _make_client()
        with patch(
            "api.api.v1.me.IdentityService.get_me",
            new_callable=AsyncMock,
            side_effect=NotFoundError("User account not found."),
        ):
            resp = client.get("/v1/me", headers={"Authorization": "Bearer fake-token"})

        assert resp.status_code == 404
        body = resp.json()
        assert "error" in body
        assert body["error"]["code"] == "RESOURCE_NOT_FOUND"
        assert "request_id" in body["error"]


# ---------------------------------------------------------------------------
# PATCH /v1/me
# ---------------------------------------------------------------------------


class TestPatchMe:
    def test_patch_updates_profile_fields(self):
        """PATCH /v1/me returns 200 and echoes updated MeResponse."""
        updated = _ME_RESPONSE.model_copy(
            update={"display_name": "Updated Name", "curriculum": "IB"}
        )
        client = _make_client()
        with patch(
            "api.api.v1.me.IdentityService.update_me",
            new_callable=AsyncMock,
            return_value=updated,
        ):
            resp = client.patch(
                "/v1/me",
                headers={"Authorization": "Bearer fake-token"},
                json={"display_name": "Updated Name", "curriculum": "IB"},
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["display_name"] == "Updated Name"
        assert body["curriculum"] == "IB"

    def test_patch_rejects_oversized_display_name(self):
        """PATCH /v1/me with display_name > 120 chars returns 422 (Pydantic)."""
        client = _make_client()
        resp = client.patch(
            "/v1/me",
            headers={"Authorization": "Bearer fake-token"},
            json={"display_name": "X" * 121},
        )
        assert resp.status_code == 422

    def test_patch_requires_auth_no_token(self):
        """PATCH /v1/me without a bearer token returns 401 with error envelope."""
        from api.core.dependencies import get_db

        async def _stub_db():
            session = MagicMock(spec=AsyncSession)
            yield session

        app.dependency_overrides = {get_db: _stub_db}
        client = TestClient(app, raise_server_exceptions=False)

        resp = client.patch("/v1/me", json={"display_name": "No Auth"})

        app.dependency_overrides = {}

        assert resp.status_code == 401
        body = resp.json()
        assert "error" in body
        assert body["error"]["code"] == "UNAUTHORIZED"

    def test_patch_profile_not_found_returns_404(self):
        """PATCH /v1/me when profile is missing returns 404 envelope."""
        client = _make_client()
        with patch(
            "api.api.v1.me.IdentityService.update_me",
            new_callable=AsyncMock,
            side_effect=NotFoundError("User profile not found."),
        ):
            resp = client.patch(
                "/v1/me",
                headers={"Authorization": "Bearer fake-token"},
                json={"display_name": "Ghost User"},
            )

        assert resp.status_code == 404
        body = resp.json()
        assert "error" in body
        assert body["error"]["code"] == "RESOURCE_NOT_FOUND"


class TestIdentityServiceAudit:
    async def test_update_me_writes_audit_log_and_commits(self):
        """IdentityService.update_me records an AuditLog entry and commits."""
        from api.db.models.audit import AuditLog
        from api.db.models.identity import User, UserProfile
        from api.schemas.identity import MeUpdateRequest
        from api.services.identity_service import IdentityService

        session = MagicMock(spec=AsyncSession)
        session.commit = AsyncMock()
        session.flush = AsyncMock()
        session.add = MagicMock()

        user = User(
            id=USER_ID,
            email="test@gilaniai.com",
            status="active",
            created_at=_NOW,
        )
        profile = UserProfile(
            user_id=USER_ID,
            display_name="Old Name",
            curriculum="KCSE",
            grade_level="Form 4",
            onboarding_completed=False,
            preferences={},
        )

        service = IdentityService(session)
        with (
            patch.object(
                service._repo, "get_profile", new_callable=AsyncMock, return_value=profile
            ),
            patch.object(
                service._repo, "get_user_by_id", new_callable=AsyncMock, return_value=user
            ),
            patch.object(
                service._repo, "update_profile", new_callable=AsyncMock, return_value=profile
            ) as mock_update,
        ):
            result = await service.update_me(
                _PRINCIPAL,
                MeUpdateRequest(display_name="New Name"),
            )

        mock_update.assert_awaited_once()
        session.add.assert_called_once()
        audit_entry = session.add.call_args.args[0]
        assert isinstance(audit_entry, AuditLog)
        assert audit_entry.actor_id == USER_ID
        assert audit_entry.action == "profile.updated"
        assert audit_entry.metadata_ == {"fields": ["display_name"]}
        session.commit.assert_awaited_once()
        assert result.user_id == USER_ID
