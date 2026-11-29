from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.provisioning import AuthenticatedPrincipal, provision_or_resolve_user
from api.auth.token_verifier import JWTTokenVerifier, TokenVerifier
from api.core.config import settings
from api.core.dependencies import get_db
from api.core.errors import ForbiddenError, UnauthorizedError

_bearer = HTTPBearer(auto_error=False)


def get_token_verifier() -> TokenVerifier:
    return JWTTokenVerifier(
        issuer=settings.auth_issuer,
        audience=settings.auth_audience,
        jwks_url=settings.auth_jwks_url,
        jwt_secret=settings.auth_jwt_secret,
    )


async def get_current_principal(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
    verifier: TokenVerifier = Depends(get_token_verifier),
) -> AuthenticatedPrincipal:
    if creds is None or not creds.credentials:
        raise UnauthorizedError("Missing bearer token.")

    claims = verifier.verify(creds.credentials)
    return await provision_or_resolve_user(db, claims)


def require_roles(
    *allowed_roles: str,
) -> Callable[..., Coroutine[Any, Any, AuthenticatedPrincipal]]:
    async def _dependency(
        principal: AuthenticatedPrincipal = Depends(get_current_principal),
    ) -> AuthenticatedPrincipal:
        if not any(role in allowed_roles for role in principal.roles):
            raise ForbiddenError("Insufficient permissions for this resource.")
        return principal

    return _dependency
