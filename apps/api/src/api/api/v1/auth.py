"""
FastAPI Authentication API Routes (/v1/auth).

Exposes strictly passwordless authentication endpoints:
- POST /v1/auth/otp/send: Unified login/registration sending 6-digit code via email or SMS
- POST /v1/auth/otp/verify: Verifies code and returns Bearer session + onboarding status
- POST /v1/auth/complete-profile: Learner onboarding (name, curriculum, age declaration)
- POST /v1/auth/refresh: Session refresh
- POST /v1/auth/logout: Revoke active session
- GET /v1/auth/google: Google OAuth initiation
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.client import SupabaseAuthClient
from api.auth.dependencies import get_current_principal, get_token_verifier
from api.auth.provisioning import AuthenticatedPrincipal
from api.auth.token_verifier import TokenVerifier
from api.db.session import get_db
from api.schemas.auth import (
    AuthMessageResponse,
    AuthSessionResponse,
    CompleteProfileRequest,
    GuardianConsentConfirmRequest,
    GuardianConsentRequest,
    GuardianConsentResponse,
    OAuthCodeExchangeRequest,
    OAuthUrlResponse,
    RefreshSessionRequest,
    SendOtpRequest,
    UserSessionProfile,
    VerifyOtpRequest,
)
from api.services.auth_service import AuthService
from api.services.guardian_consent_service import GuardianConsentService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])
_bearer = HTTPBearer(auto_error=False)


def _set_no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store, private"
    response.headers["Pragma"] = "no-cache"


def get_auth_client() -> SupabaseAuthClient:
    return SupabaseAuthClient()


def get_auth_service(
    db: AsyncSession = Depends(get_db),
    auth_client: SupabaseAuthClient = Depends(get_auth_client),
    verifier: TokenVerifier = Depends(get_token_verifier),
) -> AuthService:
    return AuthService(db=db, auth_client=auth_client, token_verifier=verifier)


@router.post(
    "/otp/send",
    response_model=AuthMessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Send passwordless OTP (Email or SMS)",
    description=(
        "Sends a 6-digit OTP code to the user's chosen channel ('email' or 'sms') and destination. "
        "Unified for both login and registration."
    ),
)
async def send_otp(
    req: SendOtpRequest,
    service: AuthService = Depends(get_auth_service),
) -> Any:
    return await service.send_otp(req)


@router.post(
    "/otp/verify",
    response_model=AuthSessionResponse,
    status_code=status.HTTP_200_OK,
    summary="Verify passwordless OTP",
    description=(
        "Verifies the 6-digit OTP code against the email or phone number. "
        "Returns a Bearer session, user profile, and `is_new_user` flag."
    ),
)
async def verify_otp(
    req: VerifyOtpRequest,
    response: Response,
    service: AuthService = Depends(get_auth_service),
) -> Any:
    _set_no_store(response)
    return await service.verify_otp(req)


@router.post(
    "/complete-profile",
    response_model=UserSessionProfile,
    status_code=status.HTTP_200_OK,
    summary="Complete onboarding profile",
    description=(
        "Completes a learner profile. Privileged roles are assigned separately by administrators."
    ),
)
async def complete_profile(
    req: CompleteProfileRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: AuthService = Depends(get_auth_service),
) -> Any:
    return await service.complete_profile(principal, req)


@router.post(
    "/guardian-consent/request",
    response_model=GuardianConsentResponse,
    summary="Request verified parent or guardian consent",
)
async def request_guardian_consent(
    req: GuardianConsentRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> GuardianConsentResponse:
    return await GuardianConsentService(db).request(principal, req.guardian_email)


@router.post(
    "/guardian-consent/confirm",
    response_model=GuardianConsentResponse,
    summary="Record a parent or guardian consent decision",
)
async def confirm_guardian_consent(
    req: GuardianConsentConfirmRequest,
    db: AsyncSession = Depends(get_db),
) -> GuardianConsentResponse:
    return await GuardianConsentService(db).confirm(req)


@router.post(
    "/guardian-consent/withdraw",
    response_model=GuardianConsentResponse,
    summary="Withdraw guardian consent for a learner account",
)
async def withdraw_guardian_consent(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> GuardianConsentResponse:
    return await GuardianConsentService(db).withdraw(principal)


@router.post(
    "/refresh",
    response_model=AuthSessionResponse,
    status_code=status.HTTP_200_OK,
    summary="Refresh session",
    description="Exchanges a valid refresh token for a fresh Bearer access token.",
)
async def refresh_session(
    req: RefreshSessionRequest,
    response: Response,
    service: AuthService = Depends(get_auth_service),
) -> Any:
    _set_no_store(response)
    return await service.refresh_session(req)


@router.post(
    "/logout",
    response_model=AuthMessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Log out",
    description="Revokes the current session and bearer token.",
)
async def logout(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    service: AuthService = Depends(get_auth_service),
) -> Any:
    token = creds.credentials if creds else None
    return await service.logout(token)


@router.get(
    "/google",
    response_model=OAuthUrlResponse,
    status_code=status.HTTP_200_OK,
    summary="Google OAuth initiation",
    description="Returns the Google OAuth login authorization URL.",
)
async def google_oauth(
    response: Response,
    redirect_to: str | None = Query(default=None, description="Client redirect URI"),
    service: AuthService = Depends(get_auth_service),
) -> Any:
    _set_no_store(response)
    return service.get_google_oauth_url(redirect_to=redirect_to)


@router.post(
    "/google/exchange",
    response_model=AuthSessionResponse,
    status_code=status.HTTP_200_OK,
    summary="Exchange Google OAuth code",
    description="Exchanges a one-time Google authorization code using its PKCE verifier.",
)
async def exchange_google_oauth_code(
    req: OAuthCodeExchangeRequest,
    response: Response,
    service: AuthService = Depends(get_auth_service),
) -> Any:
    _set_no_store(response)
    return await service.exchange_google_oauth_code(req)
