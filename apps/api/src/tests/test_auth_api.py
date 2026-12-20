"""
Unit and route tests for FastAPI passwordless /v1/auth endpoints.
"""

from __future__ import annotations

import base64
import hashlib
import json
import uuid
from typing import cast
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from api.api.v1.auth import get_auth_service
from api.auth.client import SupabaseAuthClient
from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db
from api.core.errors import BadRequestError, UnauthorizedError
from api.db.repositories.identity_repository import IdentityRepository
from api.main import app
from api.schemas.auth import (
    AuthMessageResponse,
    AuthSessionResponse,
    OAuthCodeExchangeRequest,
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
                "role": "student",
                "curriculum": "CBC",
                "age_confirmed_18_plus": True,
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
    mock_service.get_google_oauth_url = AsyncMock(
        return_value=OAuthUrlResponse(
            url="https://supabase.example/authorize?provider=google",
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

    with pytest.raises(ValidationError):
        CompleteProfileRequest.model_validate({"display_name": "Missing Age Declaration"})

    with pytest.raises(ValidationError, match="guardian consent"):
        CompleteProfileRequest(
            display_name="Young Learner",
            role="student",
            age_confirmed_18_plus=False,
            guardian_consent=False,
        )

    with pytest.raises(ValidationError):
        CompleteProfileRequest.model_validate(
            {
                "display_name": "Self-promoting Teacher",
                "role": "teacher",
                "age_confirmed_18_plus": True,
            }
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


@pytest.mark.asyncio
async def test_google_oauth_rejects_untrusted_redirect():
    auth_client = MagicMock()
    service = AuthService(
        db=MagicMock(),
        auth_client=auth_client,
        token_verifier=MagicMock(),
    )

    with pytest.raises(BadRequestError, match="redirect URI is not allowed"):
        await service.get_google_oauth_url("https://attacker.example/callback")

    auth_client.get_oauth_sign_in_url.assert_not_called()


@pytest.mark.asyncio
async def test_existing_teacher_cannot_complete_profile_as_under_18(
    dummy_principal: AuthenticatedPrincipal,
):
    identity_repo = MagicMock()
    identity_repo.get_active_roles = AsyncMock(return_value=["teacher"])
    identity_repo.get_profile = AsyncMock()
    service = AuthService(
        db=MagicMock(),
        auth_client=MagicMock(),
        token_verifier=MagicMock(),
        identity_repo=cast(IdentityRepository, identity_repo),
    )

    from api.schemas.auth import CompleteProfileRequest

    req = CompleteProfileRequest(
        display_name="Teacher Account",
        role="student",
        age_confirmed_18_plus=False,
        guardian_consent=True,
        guardian_name="Jane Wanjiku",
        guardian_email="jane@example.com",
    )

    with pytest.raises(BadRequestError, match="18 or older"):
        await service.complete_profile(dummy_principal, req)

    identity_repo.get_profile.assert_not_awaited()


@pytest.mark.asyncio
async def test_google_oauth_pkce_creates_server_verifier_and_client_secret():
    redis_client = MagicMock()
    redis_client.set = AsyncMock(return_value=True)
    auth_client = MagicMock()
    auth_client.get_oauth_sign_in_url.return_value = "https://supabase.example/authorize"
    service = AuthService(
        db=MagicMock(),
        auth_client=auth_client,
        token_verifier=MagicMock(),
    )

    response = await service.get_google_oauth_url(
        use_pkce=True,
        redis=cast(Redis, redis_client),
    )

    assert response.state
    assert response.flow_secret
    redis_client.set.assert_awaited_once()
    key, raw_record = redis_client.set.call_args.args[:2]
    record = json.loads(raw_record)
    verifier = record["code_verifier"]
    expected_challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .rstrip(b"=")
        .decode("ascii")
    )
    assert key == f"oauth:pkce:{response.state}"
    assert len(verifier) >= 43
    actual_challenge = auth_client.get_oauth_sign_in_url.call_args.kwargs["code_challenge"]
    assert actual_challenge == expected_challenge
    assert auth_client.get_oauth_sign_in_url.call_args.kwargs["state"] == response.state
    assert redis_client.set.call_args.kwargs["ex"] == 300


@pytest.mark.asyncio
async def test_google_oauth_exchange_rejects_wrong_flow_secret():
    expected_secret = "expected-flow-secret-value-long-enough"
    redis_client = MagicMock()
    redis_client.get = AsyncMock(
        return_value=json.dumps(
            {
                "code_verifier": "server-held-pkce-verifier",
                "flow_secret_hash": hashlib.sha256(expected_secret.encode()).hexdigest(),
            }
        ).encode()
    )
    redis_client.delete = AsyncMock(return_value=1)
    auth_client = MagicMock()
    auth_client.exchange_oauth_code = AsyncMock()
    service = AuthService(
        db=MagicMock(),
        auth_client=auth_client,
        token_verifier=MagicMock(),
    )
    request = OAuthCodeExchangeRequest(
        code="one-time-auth-code",
        state="s" * 43,
        flow_secret="wrong-flow-secret-value-that-is-long-enough",
    )

    with pytest.raises(UnauthorizedError, match="could not be verified"):
        await service.exchange_google_oauth_code(request, cast(Redis, redis_client))

    redis_client.delete.assert_not_awaited()
    auth_client.exchange_oauth_code.assert_not_awaited()


def test_supabase_oauth_authorize_url_uses_pkce_s256():
    client = SupabaseAuthClient(
        base_url="https://supabase.example/",
        api_key="test-anon-key",
    )
    url = client.get_oauth_sign_in_url(
        provider="google",
        redirect_to="https://gilaniai.site/callback",
        code_challenge="challenge-value",
        state="state-value",
    )

    assert "response_type=code" in url
    assert "code_challenge_method=S256" in url
    assert "code_challenge=challenge-value" in url
    assert "state=state-value" in url
