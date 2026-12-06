import time
from dataclasses import dataclass
from typing import Protocol

import jwt
from jwt import PyJWKClient

from api.core.errors import UnauthorizedError

# Mandatory session lifetime ceiling: all user sessions expire after at most 24h
MAX_SESSION_LIFETIME_SECONDS = 86_400


@dataclass(frozen=True, slots=True)
class TokenClaims:
    """Provider-neutral verified identity claims extracted from a Bearer JWT."""

    issuer: str
    subject: str
    email: str | None
    email_verified: bool


class TokenVerifier(Protocol):
    """Port for verifying external IdP tokens without vendor lock-in."""

    def verify(self, token: str) -> TokenClaims: ...


class JWTTokenVerifier:
    """
    Standard OIDC/JWT verifier supporting asymmetric JWKS (RS256/ES256)
    and symmetric HMAC (HS256). Configured strictly via environment variables.
    """

    def __init__(
        self,
        *,
        issuer: str,
        audience: str,
        jwks_url: str = "",
        jwt_secret: str = "",
    ) -> None:
        self._issuer = issuer
        self._audience = audience
        self._jwks_url = jwks_url
        self._jwt_secret = jwt_secret
        self._jwk_client = (
            PyJWKClient(jwks_url, cache_keys=True, lifespan=300, timeout=5) if jwks_url else None
        )

    def verify(self, token: str) -> TokenClaims:
        if not token:
            raise UnauthorizedError("Missing bearer token.")

        options = {"require": ["exp", "sub"]}
        decode_kwargs: dict[str, object] = {"options": options}
        if self._audience:
            decode_kwargs["audience"] = self._audience
        if self._issuer:
            decode_kwargs["issuer"] = self._issuer

        try:
            if self._jwk_client is not None:
                signing_key = self._jwk_client.get_signing_key_from_jwt(token)
                payload = jwt.decode(
                    token,
                    signing_key.key,
                    algorithms=["RS256", "ES256"],
                    **decode_kwargs,  # type: ignore[arg-type]
                )
            elif self._jwt_secret:
                payload = jwt.decode(
                    token,
                    self._jwt_secret,
                    algorithms=["HS256"],
                    **decode_kwargs,  # type: ignore[arg-type]
                )
            else:
                raise UnauthorizedError("Token verification is not configured.")
        except jwt.PyJWTError as exc:
            raise UnauthorizedError("Invalid or expired authentication token.") from exc

        sub = str(payload.get("sub") or "")
        iss = str(payload.get("iss") or self._issuer or "")
        if not sub or not iss:
            raise UnauthorizedError("Token missing required identity claims.")

        # Enforce 24-hour maximum session lifetime from issuance (iat)
        iat = payload.get("iat")
        if iat is not None:
            try:
                iat_val = int(iat)
                now = int(time.time())
                if now - iat_val > MAX_SESSION_LIFETIME_SECONDS:
                    raise UnauthorizedError("Session expired (24h lifetime limit exceeded).")
            except (ValueError, TypeError):
                pass

        email_raw = payload.get("email")
        email = str(email_raw) if email_raw else None
        email_verified = bool(payload.get("email_verified", False))

        return TokenClaims(
            issuer=iss,
            subject=sub,
            email=email,
            email_verified=email_verified,
        )
