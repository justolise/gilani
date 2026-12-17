"""
Authentication service.

Orchestrates passwordless authentication via email/SMS OTP, Google OAuth,
session refresh, and first-time onboarding (display_name, role, curriculum).
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.client import SupabaseAuthClient
from api.auth.provisioning import (
    AuthenticatedPrincipal,
    invalidate_principal_cache,
    provision_or_resolve_user,
)
from api.auth.token_verifier import TokenVerifier
from api.core.errors import BadRequestError, UnauthorizedError
from api.db.repositories.identity_repository import IdentityRepository
from api.schemas.auth import (
    AuthMessageResponse,
    AuthSessionResponse,
    CompleteProfileRequest,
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

        is_new_user = not bool(profile and profile.onboarding_completed)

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
                f"A 6-digit verification code has been sent to {dest_display} via {channel_name}."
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
        - Specify role ('student' or 'teacher')
        - Set curriculum preference (e.g. KCSE)
        - Mark onboarding_completed = True
        """
        profile = await self._identity_repo.get_profile(principal.user_id)
        if not profile:
            raise BadRequestError("User profile does not exist.")

        from datetime import UTC, datetime

        existing_prefs = dict(getattr(profile, "preferences", None) or {})
        existing_prefs["age_confirmed_18_plus"] = req.age_confirmed_18_plus
        if not req.age_confirmed_18_plus:
            existing_prefs["guardian_consent"] = req.guardian_consent
            existing_prefs["guardian_name"] = req.guardian_name
            existing_prefs["guardian_email"] = req.guardian_email
        existing_prefs["consent_recorded_at"] = datetime.now(UTC).isoformat()

        # Update profile with username, curriculum, grade_level, preferences, and onboarding flag
        profile = await self._identity_repo.update_profile(
            profile,
            display_name=req.display_name,
            curriculum=req.curriculum,
            grade_level=req.grade_level,
            onboarding_completed=True,
            preferences=existing_prefs,
        )

        # Assign chosen role if not already assigned
        await self._identity_repo.assign_role(principal.user_id, req.role)
        await self._db.commit()
        invalidate_principal_cache(principal.user_id)

        active_roles = await self._identity_repo.get_active_roles(principal.user_id)
        if not active_roles:
            active_roles = [req.role]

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
            logger.warning(\n                "External auth sign-out failed after local token revocation",\n                exc_info=True,\n            )

        return AuthMessageResponse(message="Successfully logged out.")

    def get_google_oauth_url(self, redirect_to: str | None = None) -> OAuthUrlResponse:
        """Get the Google OAuth authorization redirect URL."""
        url = self._client.get_oauth_sign_in_url(
            provider="google",
            redirect_to=redirect_to,
            scopes="email profile",
        )
        return OAuthUrlResponse(url=url, provider="google")
