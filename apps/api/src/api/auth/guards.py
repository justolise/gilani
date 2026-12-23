"""
Reusable Authentication, JWT Guards, Role Guards, and RBAC Decorators.

Provides:
- `JWTGuard` / `get_current_principal`: Enforces valid Bearer JWT + resolves application principal.
- `RoleGuard`: Configurable dependency enforcing specific role memberships.
- `require_student`: Guard requiring 'student', 'teacher', or 'admin' (all authenticated learners).
- `require_teacher`: Guard requiring 'teacher' or 'admin'.
- `require_admin`: Guard strictly requiring 'admin'.
- `@has_roles(*roles)`: Function decorator for service-layer or endpoint-level RBAC enforcement.
"""

from __future__ import annotations

import functools
import hmac
import inspect
import logging
import time
from collections.abc import Callable
from typing import Any, TypeVar

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.provisioning import AuthenticatedPrincipal, provision_or_resolve_user
from api.auth.token_verifier import JWTTokenVerifier, TokenVerifier
from api.core.config import settings
from api.core.errors import ForbiddenError, UnauthorizedError
from api.db.repositories.identity_repository import IdentityRepository
from api.db.session import get_db

logger = logging.getLogger(__name__)

_bearer = HTTPBearer(auto_error=False)

F = TypeVar("F", bound=Callable[..., Any])


class JWTGuard:
    """
    Standard JWT verification guard.
    Extracts Bearer token from the Authorization header and resolves the PostgreSQL principal.
    """

    def __init__(self, verifier_factory: Callable[[], TokenVerifier] | None = None) -> None:
        self._verifier_factory = verifier_factory or get_token_verifier

    async def __call__(
        self,
        request: Request,
        creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
        db: AsyncSession = Depends(get_db),
    ) -> AuthenticatedPrincipal:
        if creds is None or not creds.credentials:
            raise UnauthorizedError("Missing bearer token.")

        started_at = time.perf_counter()
        verifier = self._verifier_factory()
        verify_started_at = time.perf_counter()
        claims = verifier.verify(creds.credentials)
        verify_ms = (time.perf_counter() - verify_started_at) * 1000
        resolve_started_at = time.perf_counter()
        principal = await provision_or_resolve_user(db, claims, use_cache=False)
        profile = await IdentityRepository(db).get_profile(principal.user_id)
        preferences = dict(profile.preferences or {}) if profile else {}
        is_minor = preferences.get("age_group") == "under_18"
        consent_approved = preferences.get("guardian_consent_status") == "approved"
        allowed_incomplete_routes = {
            "/v1/me",
            "/v1/auth/complete-profile",
            "/v1/auth/guardian-consent/request",
            "/v1/auth/guardian-consent/withdraw",
            "/v1/auth/logout",
        }
        if profile and not profile.onboarding_completed:
            allowed = allowed_incomplete_routes
            if is_minor and not consent_approved:
                allowed = {
                    "/v1/me",
                    "/v1/auth/guardian-consent/request",
                    "/v1/auth/guardian-consent/withdraw",
                    "/v1/auth/logout",
                }
            if request.url.path not in allowed:
                raise ForbiddenError("Complete account setup before using GilaniAI.")
        if (
            is_minor
            and not consent_approved
            and request.url.path
            not in {
                "/v1/auth/guardian-consent/request",
                "/v1/auth/guardian-consent/withdraw",
                "/v1/auth/logout",
            }
        ):
            raise ForbiddenError(
                "A parent or guardian must approve this learner account before it can be used."
            )
        resolve_ms = (time.perf_counter() - resolve_started_at) * 1000
        if request.url.path.startswith("/v1/chat/"):
            logger.info(
                "[auth.performance] jwt_verify_ms=%.2f principal_resolve_ms=%.2f total_ms=%.2f",
                verify_ms,
                resolve_ms,
                (time.perf_counter() - started_at) * 1000,
            )
        return principal


@functools.lru_cache(maxsize=4)
def _cached_token_verifier(
    issuer: str,
    audience: str,
    jwks_url: str,
    jwt_secret: str,
) -> TokenVerifier:
    return JWTTokenVerifier(
        issuer=issuer,
        audience=audience,
        jwks_url=jwks_url,
        jwt_secret=jwt_secret,
    )


def get_token_verifier() -> TokenVerifier:
    """Factory returning cached JWTTokenVerifier keyed by active auth config."""
    return _cached_token_verifier(
        settings.auth_issuer,
        settings.auth_audience,
        settings.auth_jwks_url,
        settings.auth_jwt_secret,
    )


# Standard singleton instance of the JWTGuard
jwt_guard = JWTGuard()


async def get_current_principal(
    principal: AuthenticatedPrincipal = Depends(jwt_guard),
) -> AuthenticatedPrincipal:
    """FastAPI dependency resolving the authenticated principal."""
    return principal


class RoleGuard:
    """
    Role-Based Access Control (RBAC) Guard dependency.

    Usage in FastAPI route:
      @router.get("/admin/users", dependencies=[Depends(RoleGuard("admin"))])
      or
      @router.get("/teacher/queue")
      async def get_queue(principal: AuthenticatedPrincipal = Depends(require_teacher)):
          ...
    """

    def __init__(self, *allowed_roles: str) -> None:
        if not allowed_roles:
            raise ValueError("RoleGuard must specify at least one allowed role.")
        self.allowed_roles = set(allowed_roles)

    async def __call__(
        self,
        principal: AuthenticatedPrincipal = Depends(get_current_principal),
    ) -> AuthenticatedPrincipal:
        user_roles = set(principal.roles)
        # 'admin' has superuser bypass on all student/teacher guarded routes
        if not (self.allowed_roles.intersection(user_roles) or "admin" in user_roles):
            required = ", ".join(sorted(self.allowed_roles))
            raise ForbiddenError(f"Insufficient permissions. Required role(s): {required}")
        return principal


# Pre-configured convenient guard dependencies
require_admin = RoleGuard("admin")
require_teacher = RoleGuard("teacher", "admin")
require_student = RoleGuard("student", "teacher", "admin")


def require_roles(
    *allowed_roles: str,
) -> RoleGuard:
    """Factory function returning a RoleGuard callable dependency."""
    return RoleGuard(*allowed_roles)


def has_roles(*allowed_roles: str) -> Callable[[F], F]:
    """
    Decorator for async methods or functions to enforce RBAC.
    Inspects kwargs or args for an `AuthenticatedPrincipal` instance,
    or checks the current principal context.

    Usage:
        @has_roles("teacher", "admin")
        async def review_escalation(escalation_id: UUID, principal: AuthenticatedPrincipal):
            ...
    """
    target_roles = set(allowed_roles)

    def decorator(func: F) -> F:
        @functools.wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            principal: AuthenticatedPrincipal | None = None

            # Look up principal in kwargs
            for val in kwargs.values():
                if isinstance(val, AuthenticatedPrincipal):
                    principal = val
                    break

            # Look up principal in positional args
            if principal is None:
                for arg in args:
                    if isinstance(arg, AuthenticatedPrincipal):
                        principal = arg
                        break

            if principal is None:
                raise ForbiddenError("RBAC check failed: No authenticated principal provided.")

            user_roles = set(principal.roles)
            if not (target_roles.intersection(user_roles) or "admin" in user_roles):
                required = ", ".join(sorted(target_roles))
                raise ForbiddenError(f"Access forbidden. Requires one of: {required}")

            if inspect.iscoroutinefunction(func):
                return await func(*args, **kwargs)
            return func(*args, **kwargs)

        return wrapper  # type: ignore[return-value]

    return decorator


async def verify_cron_secret(
    request: Request,
) -> bool:
    """Verify that the request comes from an authorized cron worker or scheduler."""
    expected_secret = settings.cron_secret
    if not expected_secret:
        raise UnauthorizedError("Cron secret is not configured on this server.")

    auth_header = request.headers.get("authorization", "")
    cron_header = request.headers.get("x-cron-secret", "")

    token = ""
    if auth_header.startswith("Bearer "):
        token = auth_header[7:].strip()
    elif cron_header:
        token = cron_header.strip()

    if not token or not hmac.compare_digest(token, expected_secret):
        raise UnauthorizedError("Invalid or missing cron authentication credentials.")

    return True
