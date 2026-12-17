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
    issued_at: int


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

        if not self._issuer or not self._audience:
            raise UnauthorizedError("Token issuer and audience verification are not configured.")

        options = {"require": ["exp", "iat", "sub", "iss", "aud"]}
        decode_kwargs: dict[str, object] = {
            "options": options,
            "audience": self._audience,
            "issuer": self._issuer,
            "leeway": 30,
        }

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
        iss = str(payload.get("iss") or "")
        if not sub or not iss or iss != self._issuer:
            raise UnauthorizedError("Token missing required identity claims.")

        # Enforce 24-hour maximum session lifetime from issuance (iat)
        iat = payload.get("iat")
        if isinstance(iat, bool) or not isinstance(iat, (int, float, str)):
            raise UnauthorizedError("Token has an invalid issuance time.")
        try:
            iat_val = int(iat)
        except (ValueError, TypeError):
            raise UnauthorizedError("Token has an invalid issuance time.") from None
        now = int(time.time())
        if iat_val > now + 30:
            raise UnauthorizedError("Token issuance time is in the future.")
        if now - iat_val > MAX_SESSION_LIFETIME_SECONDS:
            raise UnauthorizedError("Session expired (24h lifetime limit exceeded).")

        email_raw = payload.get("email")
        email = str(email_raw) if email_raw else None
        email_verified = bool(payload.get("email_verified", False))

        return TokenClaims(
            issuer=iss,
            subject=sub,
            email=email,
            email_verified=email_verified,
            issued_at=iat_val,
        )
