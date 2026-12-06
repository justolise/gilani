"""
Unit and route tests for FastAPI passwordless /v1/auth endpoints.
"""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from api.api.v1.auth import get_auth_service
from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db
from api.main import app
from api.schemas.auth import (
    AuthMessageResponse,
    AuthSessionResponse,
    OAuthUrlResponse,
    UserSessionProfile,
)
from api.services.auth_service import AuthService

TEST_USER_ID = uuid.UUID("44444444-4444-4444-4444-444444444444")

_DUMMY_SESSION_RESPONSE = AuthSessionResponse(
    access_token="mock.access.token",
    refresh_token="mock.refresh.token",
    token_type="bearer",
    expires_in=3600,
    user=UserSessionProfile(
        id=TEST_USER_ID,
        email="learner@example.com",
        phone=None,
        display_name="LearnerOne",
        roles=["student"],
        curriculum="KCSE",
        onboarding_completed=False,
    ),
    is_new_user=True,
)


@pytest.fixture
def dummy_principal() -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(
        user_id=TEST_USER_ID,
        email="learner@example.com",
        roles=("student",),
        status="active",
    )


def _setup_test_client(
    mock_service: MagicMock,
    principal: AuthenticatedPrincipal | None = None,
) -> TestClient:
    async def _stub_db():
        session = MagicMock(spec=AsyncSession)
        session.commit = AsyncMock()
        session.flush = AsyncMock()
        session.add = MagicMock()
        yield session

    app.dependency_overrides = {
        get_db: _stub_db,
        get_auth_service: lambda: mock_service,
    }
    if principal:
        app.dependency_overrides[get_current_principal] = lambda: principal

    return TestClient(app, raise_server_exceptions=False)


def test_send_otp_email():
    mock_service = MagicMock(spec=AuthService)
    mock_service.send_otp = AsyncMock(
        return_value=AuthMessageResponse(
            message="A 6-digit verification code has been sent to learner@example.com via EMAIL."
        )
    )
    client = _setup_test_client(mock_service)
    try:
        resp = client.post(
            "/v1/auth/otp/send",
            json={"channel": "email", "destination": "learner@example.com"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert "EMAIL" in data["message"]
        mock_service.send_otp.assert_awaited_once()
    finally:
        app.dependency_overrides.clear()


def test_send_otp_sms():
    mock_service = MagicMock(spec=AuthService)
    mock_service.send_otp = AsyncMock(
        return_value=AuthMessageResponse(
            message="A 6-digit verification code has been sent to +254712345678 via SMS."
        )
    )
    client = _setup_test_client(mock_service)
    try:
        resp = client.post(
            "/v1/auth/otp/send",
            json={"channel": "sms", "destination": "+254712345678"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert "SMS" in data["message"]
        mock_service.send_otp.assert_awaited_once()
    finally:
        app.dependency_overrides.clear()


def test_verify_otp():
    mock_service = MagicMock(spec=AuthService)
    mock_service.verify_otp = AsyncMock(return_value=_DUMMY_SESSION_RESPONSE)
    client = _setup_test_client(mock_service)
    try:
        resp = client.post(
            "/v1/auth/otp/verify",
            json={
                "channel": "email",
                "destination": "learner@example.com",
                "token": "123456",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["access_token"] == "mock.access.token"
        assert data["is_new_user"] is True
        assert data["user"]["onboarding_completed"] is False
        mock_service.verify_otp.assert_awaited_once()
    finally:
        app.dependency_overrides.clear()


def test_complete_profile(dummy_principal: AuthenticatedPrincipal):
    mock_service = MagicMock(spec=AuthService)
    completed_profile = UserSessionProfile(
        id=TEST_USER_ID,
        email="learner@example.com",
        display_name="JaneDoe",
        roles=["teacher"],
        curriculum="CBC",
        onboarding_completed=True,
    )
    mock_service.complete_profile = AsyncMock(return_value=completed_profile)
    client = _setup_test_client(mock_service, principal=dummy_principal)
    try:
        resp = client.post(
            "/v1/auth/complete-profile",
            json={
                "display_name": "JaneDoe",
                "role": "teacher",
                "curriculum": "CBC",
            },
            headers={"Authorization": "Bearer mock.access.token"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["display_name"] == "JaneDoe"
        assert "teacher" in data["roles"]
        assert data["onboarding_completed"] is True
        mock_service.complete_profile.assert_awaited_once()
    finally:
        app.dependency_overrides.clear()


def test_refresh_session():
    mock_service = MagicMock(spec=AuthService)
    mock_service.refresh_session = AsyncMock(return_value=_DUMMY_SESSION_RESPONSE)
    client = _setup_test_client(mock_service)
    try:
        resp = client.post(
            "/v1/auth/refresh",
            json={"refresh_token": "valid.refresh.token"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["access_token"] == "mock.access.token"
        mock_service.refresh_session.assert_awaited_once()
    finally:
        app.dependency_overrides.clear()


def test_logout():
    mock_service = MagicMock(spec=AuthService)
    mock_service.logout = AsyncMock(
        return_value=AuthMessageResponse(message="Successfully logged out.")
    )
    client = _setup_test_client(mock_service)
    try:
        resp = client.post(
            "/v1/auth/logout",
            headers={"Authorization": "Bearer mock.access.token"},
        )
        assert resp.status_code == 200
        assert resp.json()["success"] is True
        mock_service.logout.assert_awaited_once_with("mock.access.token")
    finally:
        app.dependency_overrides.clear()


def test_google_oauth_url():
    mock_service = MagicMock(spec=AuthService)
    mock_service.get_google_oauth_url = MagicMock(
        return_value=OAuthUrlResponse(
            url="https://example.supabase.co/auth/v1/authorize?provider=google&redirect_to=/callback",
            provider="google",
        )
    )
    client = _setup_test_client(mock_service)
    try:
        resp = client.get("/v1/auth/google?redirect_to=/callback")
        assert resp.status_code == 200
        data = resp.json()
        assert data["provider"] == "google"
        assert "provider=google" in data["url"]
        mock_service.get_google_oauth_url.assert_called_once()
    finally:
        app.dependency_overrides.clear()


def test_complete_profile_under_18_requires_guardian_consent():
    from pydantic import ValidationError

    from api.schemas.auth import CompleteProfileRequest

    with pytest.raises(ValidationError, match="guardian consent"):
        CompleteProfileRequest(
            display_name="Young Learner",
            role="student",
            age_confirmed_18_plus=False,
            guardian_consent=False,
        )

    with pytest.raises(ValidationError, match="at least 18"):
        CompleteProfileRequest(
            display_name="Young Teacher",
            role="teacher",
            age_confirmed_18_plus=False,
            guardian_consent=True,
            guardian_name="Parent Name",
            guardian_email="parent@example.com",
        )

    valid = CompleteProfileRequest(
        display_name="Young Learner",
        role="student",
        age_confirmed_18_plus=False,
        guardian_consent=True,
        guardian_name="Jane Wanjiku",
        guardian_email="jane@example.com",
    )
    assert valid.guardian_email == "jane@example.com"
