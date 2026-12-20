"""
Authentication service.

Orchestrates passwordless authentication via email/SMS OTP, Google OAuth,
session refresh, and first-time onboarding (display_name, role, curriculum).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import secrets
from typing import Any
from urllib.parse import urlsplit

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.client import SupabaseAuthClient
from api.auth.provisioning import (
    AuthenticatedPrincipal,
    invalidate_principal_cache,
    provision_or_resolve_user,
)
from api.auth.token_verifier import TokenVerifier
from api.core.config import settings
from api.core.errors import AppError, BadRequestError, UnauthorizedError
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
                f"Verification request accepted for {dest_display} via {channel_name}. "
                "Delivery depends on the configured authentication provider. "
                "For email, check your inbox and spam folder; wait 60 seconds before retrying."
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
        - Set curriculum preference (e.g. KCSE)
        - Record age/guardian consent
        - Assign the default student role only when no role already exists
        - Mark onboarding_completed = True
        """
        active_roles = await self._identity_repo.get_active_roles(principal.user_id)
        if {"teacher", "admin"}.intersection(active_roles) and not req.age_confirmed_18_plus:
            raise BadRequestError("Teacher/admin access requires users to be 18 or older.")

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
        else:
            # Do not retain guardian details if the user later corrects their age declaration.
            existing_prefs.pop("guardian_consent", None)
            existing_prefs.pop("guardian_name", None)
            existing_prefs.pop("guardian_email", None)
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

        # Self-service onboarding may only create the default student role.
        # Existing teacher/admin roles are preserved and never granted or downgraded here.
        if not active_roles:
            await self._identity_repo.assign_role(principal.user_id, "student")

        await self._db.commit()
        invalidate_principal_cache(principal.user_id)

        active_roles = await self._identity_repo.get_active_roles(principal.user_id)
        if not active_roles:
            active_roles = ["student"]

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

    async def get_google_oauth_url(
        self,
        redirect_to: str | None = None,
        use_pkce: bool = False,
        redis: Redis | None = None,
    ) -> OAuthUrlResponse:
        """Get a validated Google OAuth URL, optionally creating a server-held PKCE flow."""
        if redirect_to:
            try:
                parsed = urlsplit(redirect_to)
            except ValueError as exc:
                raise BadRequestError("OAuth redirect URI is not allowed.") from exc
            if parsed.fragment or parsed.username or parsed.password:
                raise BadRequestError("OAuth redirect URI is not allowed.")

            if not parsed.scheme and not parsed.netloc:
                if parsed.path not in {"/callback", "/auth/callback"}:
                    raise BadRequestError("OAuth redirect URI is not allowed.")
            else:
                origin = f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"
                allowed_origins: set[str] = set()
                for configured in (
                    *settings.allowed_origins,
                    settings.app_url,
                    settings.site_url,
                ):
                    configured_url = urlsplit(configured)
                    if configured_url.scheme and configured_url.netloc:
                        allowed_origins.add(
                            f"{configured_url.scheme.lower()}://{configured_url.netloc.lower()}"
                        )

                is_local_http = (
                    parsed.scheme.lower() == "http"
                    and parsed.hostname in {"localhost", "127.0.0.1"}
                    and settings.environment.lower() not in {"production", "prod"}
                )
                if (
                    parsed.scheme.lower() not in {"https", "http"}
                    or parsed.path not in {"/callback", "/auth/callback"}
                    or (origin not in allowed_origins and not is_local_http)
                    or (parsed.scheme.lower() == "http" and not is_local_http)
                ):
                    raise BadRequestError("OAuth redirect URI is not allowed.")

        state: str | None = None
        flow_secret: str | None = None
        code_challenge: str | None = None
        redis_key: str | None = None

        if use_pkce:
            if redis is None:
                raise AppError(
                    code="OAUTH_STATE_UNAVAILABLE",
                    message="Secure OAuth state storage is unavailable.",
                    status_code=503,
                )

            code_verifier = secrets.token_urlsafe(64)
            state = secrets.token_urlsafe(32)
            flow_secret = secrets.token_urlsafe(32)
            code_challenge = (
                base64.urlsafe_b64encode(hashlib.sha256(code_verifier.encode()).digest())
                .rstrip(b"=")
                .decode("ascii")
            )
            redis_key = f"oauth:pkce:{state}"
            record = json.dumps(
                {
                    "code_verifier": code_verifier,
                    "flow_secret_hash": hashlib.sha256(flow_secret.encode()).hexdigest(),
                }
            )
            try:
                stored = await redis.set(redis_key, record, ex=300, nx=True)
            except Exception as exc:
                logger.exception("Could not store OAuth PKCE state")
                raise AppError(
                    code="OAUTH_STATE_UNAVAILABLE",
                    message="Secure OAuth state storage is unavailable.",
                    status_code=503,
                ) from exc
            if not stored:
                raise AppError(
                    code="OAUTH_STATE_UNAVAILABLE",
                    message="Could not initialize a secure OAuth session.",
                    status_code=503,
                )

        try:
            url = self._client.get_oauth_sign_in_url(
                provider="google",
                redirect_to=redirect_to,
                scopes="email profile",
                code_challenge=code_challenge,
                state=state,
            )
        except Exception:
            if redis is not None and redis_key:
                await redis.delete(redis_key)
            raise

        return OAuthUrlResponse(
            url=url,
            provider="google",
            state=state,
            flow_secret=flow_secret,
        )

    async def exchange_google_oauth_code(
        self,
        req: OAuthCodeExchangeRequest,
        redis: Redis,
    ) -> AuthSessionResponse:
        """Validate a one-time client-bound state and exchange a PKCE code."""
        redis_key = f"oauth:pkce:{req.state}"
        try:
            stored = await redis.get(redis_key)
        except Exception as exc:
            logger.exception("Could not read OAuth PKCE state")
            raise AppError(
                code="OAUTH_STATE_UNAVAILABLE",
                message="Secure OAuth state storage is unavailable.",
                status_code=503,
            ) from exc

        if not stored:
            raise UnauthorizedError("Google sign-in state expired or was already used.")

        try:
            record = json.loads(stored.decode("utf-8") if isinstance(stored, bytes) else stored)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            await redis.delete(redis_key)
            raise UnauthorizedError("Google sign-in state is invalid.") from exc

        code_verifier = record.get("code_verifier")
        expected_hash = record.get("flow_secret_hash")
        supplied_hash = hashlib.sha256(req.flow_secret.encode()).hexdigest()
        if (
            not isinstance(code_verifier, str)
            or not isinstance(expected_hash, str)
            or not hmac.compare_digest(expected_hash, supplied_hash)
        ):
            raise UnauthorizedError("Google sign-in could not be verified.")

        try:
            deleted = await redis.delete(redis_key)
        except Exception as exc:
            logger.exception("Could not consume OAuth PKCE state")
            raise AppError(
                code="OAUTH_STATE_UNAVAILABLE",
                message="Secure OAuth state storage is unavailable.",
                status_code=503,
            ) from exc
        if not deleted:
            raise UnauthorizedError("Google sign-in state expired or was already used.")

        raw_session = await self._client.exchange_oauth_code(req.code, code_verifier)
        return await self._resolve_and_format_session(raw_session)
