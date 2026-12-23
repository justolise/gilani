"""
Authentication service.

Orchestrates passwordless authentication via email/SMS OTP, Google OAuth,
session refresh, and first-time learner onboarding (display_name, curriculum, age declaration).
"""

from __future__ import annotations

import base64
import hashlib
import logging
import secrets
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.client import SupabaseAuthClient
from api.auth.provisioning import (
    AuthenticatedPrincipal,
    invalidate_principal_cache,
    provision_or_resolve_user,
)
from api.auth.token_verifier import TokenVerifier
from api.core.config import settings
from api.core.errors import BadRequestError, UnauthorizedError
from api.db.models.identity import GuardianConsent
from api.db.repositories.identity_repository import IdentityRepository
from api.schemas.auth import (
    AuthMessageResponse,
    AuthSessionResponse,
    CompleteProfileRequest,
    OAuthCodeExchangeRequest,
    OAuthUrlResponse,
    RefreshSessionRequest,
    SendOtpRequest,
    UserSessionProfile,
    VerifyOtpRequest,
)

logger = logging.getLogger(__name__)


class AuthService:
    """Coordinates passwordless authentication between Supabase Auth and PostgreSQL."""

    def __init__(
        self,
        db: AsyncSession,
        auth_client: SupabaseAuthClient,
        token_verifier: TokenVerifier,
        identity_repo: IdentityRepository | None = None,
    ) -> None:
        self._db = db
        self._client = auth_client
        self._verifier = token_verifier
        self._identity_repo = identity_repo or IdentityRepository(db)

    async def _resolve_and_format_session(
        self,
        raw_session: dict[str, Any],
        fallback_destination: str | None = None,
    ) -> AuthSessionResponse:
        """Helper to verify access_token, provision application user, and format response."""
        access_token = raw_session.get("access_token")
        refresh_token = raw_session.get("refresh_token") or ""
        expires_in = raw_session.get("expires_in") or 3600

        if not access_token:
            raise UnauthorizedError("No access token returned from auth provider.")

        claims = self._verifier.verify(access_token)
        principal = await provision_or_resolve_user(self._db, claims)

        profile = await self._identity_repo.get_profile(principal.user_id)
        active_roles = await self._identity_repo.get_active_roles(principal.user_id)
        if not active_roles:
            active_roles = list(principal.roles)

        is_new_user = principal.is_new_user

        user_profile = UserSessionProfile(
            id=principal.user_id,
            email=principal.email
            or (fallback_destination if "@" in (fallback_destination or "") else None),
            phone=fallback_destination
            if fallback_destination and "@" not in fallback_destination
            else None,
            display_name=profile.display_name if profile else None,
            roles=active_roles,
            curriculum=profile.curriculum if profile else "KCSE",
            onboarding_completed=bool(profile and profile.onboarding_completed),
        )

        return AuthSessionResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            token_type="bearer",
            expires_in=expires_in,
            user=user_profile,
            is_new_user=is_new_user,
        )

    async def send_otp(self, req: SendOtpRequest) -> AuthMessageResponse:
        """
        Dispatches a 6-digit OTP code to the requested email or phone number.
        Unified for both login and registration.
        """
        await self._client.send_otp(
            channel=req.channel,
            destination=req.destination,
            create_user=True,
        )
        dest_display = req.destination
        channel_name = req.channel.upper()
        return AuthMessageResponse(
            message=(
                f"Verification code request accepted for {dest_display} via {channel_name}. "
                "Actual delivery depends on the configured provider."
            )
        )

    async def verify_otp(self, req: VerifyOtpRequest) -> AuthSessionResponse:
        """
        Verifies the 6-digit OTP code and returns an authenticated Bearer session.
        If the user has not completed onboarding, `user.onboarding_completed` will be False.
        """
        res = await self._client.verify_otp(
            channel=req.channel,
            destination=req.destination,
            token=req.token,
        )
        session_data = res if "access_token" in res else res.get("session", {})
        return await self._resolve_and_format_session(
            session_data, fallback_destination=req.destination
        )

    async def complete_profile(
        self,
        principal: AuthenticatedPrincipal,
        req: CompleteProfileRequest,
    ) -> UserSessionProfile:
        """
        Allows first-time or existing users to finalize their profile:
        - Choose display name / username
        - Keep role assignment under administrator control
        - Set curriculum preference (e.g. KCSE)
        - Mark onboarding_completed = True
        """
        profile = await self._identity_repo.get_profile(principal.user_id)
        if not profile:
            raise BadRequestError("User profile does not exist.")

        from datetime import UTC, datetime

        existing_prefs = dict(getattr(profile, "preferences", None) or {})
        now = datetime.now(UTC)
        if req.age_confirmed_18_plus:
            existing_prefs["age_group"] = "18_plus"
            existing_prefs["age_confirmed_18_plus"] = True
            existing_prefs["age_declaration_recorded_at"] = now.isoformat()
        else:
            verified = await self._db.execute(
                select(GuardianConsent.id).where(
                    GuardianConsent.child_user_id == principal.user_id,
                    GuardianConsent.status == "approved",
                )
            )
            if verified.scalar_one_or_none() is None:
                raise BadRequestError(
                    "Verified parent or guardian consent is required before setup can finish."
                )
            existing_prefs["age_group"] = "under_18"
            existing_prefs["guardian_consent_status"] = "approved"

        # Update profile with username, curriculum, grade_level, preferences, and onboarding flag
        profile = await self._identity_repo.update_profile(
            profile,
            display_name=req.display_name,
            curriculum=req.curriculum,
            grade_level=req.grade_level,
            onboarding_completed=True,
            preferences=existing_prefs,
        )

        # New accounts receive the default student role during provisioning.
        # Privileged roles are granted only through the admin-controlled role workflow.
        await self._db.commit()
        invalidate_principal_cache(principal.user_id)

        active_roles = await self._identity_repo.get_active_roles(principal.user_id)
        if not active_roles:
            active_roles = list(principal.roles)

        return UserSessionProfile(
            id=principal.user_id,
            email=principal.email,
            display_name=profile.display_name,
            roles=active_roles,
            curriculum=profile.curriculum,
            onboarding_completed=True,
        )

    async def refresh_session(self, req: RefreshSessionRequest) -> AuthSessionResponse:
        """Refresh active session tokens."""
        res = await self._client.refresh_session(refresh_token=req.refresh_token)
        return await self._resolve_and_format_session(res)

    async def logout(self, access_token: str | None) -> AuthMessageResponse:
        """Revoke all previously issued access tokens for the authenticated account."""
        if not access_token:
            raise UnauthorizedError("A valid access token is required to log out.")

        claims = self._verifier.verify(access_token)
        await self._identity_repo.revoke_sessions(
            issuer=claims.issuer,
            subject=claims.subject,
        )
        await self._db.commit()

        # The database revocation is authoritative. Supabase sign-out also
        # invalidates refresh sessions; an upstream outage must not restore
        # validity to already-issued access tokens.
        try:
            await self._client.sign_out(access_token)
        except Exception:
            logger.warning(
                "External auth sign-out failed after local token revocation",
                exc_info=True,
            )

        return AuthMessageResponse(message="Successfully logged out.")

    def get_google_oauth_url(self, redirect_to: str | None = None) -> OAuthUrlResponse:
        """Create a Google OAuth URL using PKCE and a trusted web or mobile callback."""
        mobile_callback = f"{settings.site_url.rstrip('/')}/callback"
        web_callback = f"{settings.app_url.rstrip('/')}/auth/callback"
        allowed_redirects = {mobile_callback, web_callback}
        allowed_redirects.update(
            f"{origin.rstrip('/')}/auth/callback"
            for origin in settings.allowed_origins
            if origin
        )
        allowed_redirect = redirect_to or mobile_callback
        if allowed_redirect not in allowed_redirects:
            raise BadRequestError("The requested OAuth redirect URI is not allowed.")

        code_verifier = secrets.token_urlsafe(64)
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(code_verifier.encode("ascii")).digest())
            .rstrip(b"=")
            .decode("ascii")
        )
        url = self._client.get_oauth_sign_in_url(
            provider="google",
            redirect_to=allowed_redirect,
            scopes="email profile",
            code_challenge=challenge,
        )
        return OAuthUrlResponse(
            url=url,
            provider="google",
            code_verifier=code_verifier,
        )

    async def exchange_google_oauth_code(
        self, req: OAuthCodeExchangeRequest
    ) -> AuthSessionResponse:
        """Exchange a one-time OAuth authorization code using the matching PKCE verifier."""
        session_data = await self._client.exchange_code_for_session(
            code=req.code,
            code_verifier=req.code_verifier,
        )
        return await self._resolve_and_format_session(session_data)
