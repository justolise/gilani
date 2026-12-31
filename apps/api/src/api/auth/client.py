"""
Supabase GoTrue (Auth) HTTP client adapter.

Provides direct, asynchronous communication with the Supabase Auth API
using httpx, supporting email OTP, SMS phone OTP, session refresh, and OAuth.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from api.core.config import settings
from api.core.errors import AppError, BadRequestError, UnauthorizedError
from api.core.http_client import pooled_http_client

logger = logging.getLogger(__name__)


class SupabaseAuthError(AppError):
    """Specific error returned by Supabase Auth service."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(code="SUPABASE_AUTH_ERROR", message=message, status_code=status_code)


class SupabaseAuthClient:
    """
    HTTP client for Supabase GoTrue Auth REST endpoints.

    Handles strictly passwordless authentication:
      - Email OTP (send & verify)
      - SMS Phone OTP (send & verify)
      - Session refresh via refresh token
      - Logout & token revocation
      - Google OAuth URL generation
    """

    def __init__(self, base_url: str | None = None, api_key: str | None = None) -> None:
        raw_url = base_url or settings.supabase_url
        if raw_url and not raw_url.endswith("/"):
            raw_url += "/"
        self._auth_base_url = f"{raw_url}auth/v1" if raw_url else ""
        self._api_key = api_key or settings.supabase_service_key

    def _get_headers(self, bearer_token: str | None = None) -> dict[str, str]:
        headers = {
            "apikey": self._api_key,
            "Content-Type": "application/json",
        }
        if bearer_token:
            headers["Authorization"] = f"Bearer {bearer_token}"
        elif self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return headers

    def _ensure_configured(self) -> None:
        if not self._auth_base_url or not self._api_key:
            raise BadRequestError("Supabase Auth is not configured on this server.")

    async def _post(
        self,
        endpoint: str,
        json_data: dict[str, Any],
        bearer_token: str | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        self._ensure_configured()
        url = f"{self._auth_base_url}{endpoint}"
        async with pooled_http_client() as client:
            try:
                resp = await client.post(
                    url,
                    json=json_data,
                    headers=self._get_headers(bearer_token),
                    params=params,
                    timeout=10.0,
                )
            except httpx.RequestError as exc:
                logger.error("Supabase auth request failed: %s", exc)
                raise AppError(
                    code="AUTH_PROVIDER_UNREACHABLE",
                    message="Authentication provider unreachable",
                    status_code=503,
                ) from exc

        if resp.status_code >= 400:
            err_data = (
                resp.json() if "application/json" in resp.headers.get("content-type", "") else {}
            )
            msg = (
                err_data.get("msg")
                or err_data.get("error_description")
                or err_data.get("message")
                or resp.text
            )
            logger.warning("Supabase auth error [%d]: %s", resp.status_code, msg)
            if resp.status_code in (400, 422):
                raise BadRequestError(msg)
            if resp.status_code == 401:
                raise UnauthorizedError(msg)
            raise SupabaseAuthError(msg, status_code=resp.status_code)

        return resp.json() if resp.content else {}

    async def send_otp(
        self,
        channel: str,
        destination: str,
        create_user: bool = True,
        user_metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """
        Send a passwordless 6-digit OTP code to email or phone.
        - channel='email': sends to email address
        - channel='sms': sends to mobile phone number
        """
        payload: dict[str, Any] = {"create_user": create_user}
        if channel == "sms":
            payload["phone"] = destination
        else:
            payload["email"] = destination

        if user_metadata:
            payload["data"] = user_metadata

        return await self._post("/otp", payload)

    async def verify_otp(
        self,
        channel: str,
        destination: str,
        token: str,
    ) -> dict[str, Any]:
        """
        Verify a 6-digit OTP code against email or phone.
        """
        payload: dict[str, Any] = {
            "token": token,
            "type": "sms" if channel == "sms" else "email",
        }
        if channel == "sms":
            payload["phone"] = destination
        else:
            payload["email"] = destination

        return await self._post("/verify", payload)

    async def refresh_session(self, refresh_token: str) -> dict[str, Any]:
        """Refresh an active session using a refresh_token."""
        payload = {"refresh_token": refresh_token}
        return await self._post("/token?grant_type=refresh_token", payload)

    async def delete_user(self, user_id: str) -> None:
        """Delete a Supabase Auth user using the server-side service role."""
        self._ensure_configured()
        url = f"{self._auth_base_url}/admin/users/{user_id}"
        async with pooled_http_client() as client:
            try:
                resp = await client.delete(
                    url,
                    headers=self._get_headers(),
                    timeout=10.0,
                )
            except httpx.RequestError as exc:
                logger.error("Supabase auth user deletion failed: %s", exc)
                raise AppError(
                    code="AUTH_PROVIDER_UNREACHABLE",
                    message="Authentication provider unreachable",
                    status_code=503,
                ) from exc

        if resp.status_code == 404:
            # Idempotent: the upstream identity may already have been removed.
            return
        if resp.status_code >= 400:
            logger.error("Supabase admin user deletion failed [%d]", resp.status_code)
            raise SupabaseAuthError(
                "Authentication provider could not delete the account.",
                status_code=503 if resp.status_code >= 500 else 502,
            )

    async def sign_out(self, access_token: str) -> None:
        """Sign out and revoke access token."""
        self._ensure_configured()
        url = f"{self._auth_base_url}/logout"
        async with pooled_http_client() as client:
            try:
                resp = await client.post(
                    url,
                    headers=self._get_headers(access_token),
                    timeout=10.0,
                )
            except httpx.RequestError as exc:
                logger.error("Supabase sign out request failed: %s", exc)
                return
        if resp.status_code >= 400:
            logger.warning("Supabase sign out returned %d", resp.status_code)

    async def delete_user(self, user_id: str) -> None:
        """Delete a Supabase Auth user using the server-side service-role key."""
        self._ensure_configured()
        url = f"{self._auth_base_url}/admin/users/{user_id}"
        async with pooled_http_client() as client:
            try:
                response = await client.delete(
                    url,
                    headers=self._get_headers(),
                    timeout=10.0,
                )
            except httpx.RequestError as exc:
                logger.error("Supabase Auth user deletion request failed: %s", exc)
                raise AppError(
                    code="AUTH_PROVIDER_UNREACHABLE",
                    message="Authentication provider unreachable",
                    status_code=503,
                ) from exc

        # Treat an already-absent provider identity as successful/idempotent.
        if response.status_code == 404:
            return
        if response.status_code >= 400:
            logger.error("Supabase Auth user deletion failed with status %d", response.status_code)
            raise SupabaseAuthError(
                "Authentication provider could not delete the account.",
                status_code=503 if response.status_code >= 500 else 502,
            )

    def get_oauth_sign_in_url(
        self,
        provider: str,
        redirect_to: str | None = None,
        scopes: str | None = None,
        code_challenge: str | None = None,
    ) -> str:
        """Construct the OAuth authorize URL."""
        from urllib.parse import urlencode

        self._ensure_configured()
        params: dict[str, str] = {"provider": provider}
        if redirect_to:
            params["redirect_to"] = redirect_to
        if scopes:
            params["scopes"] = scopes
        if code_challenge:
            params["code_challenge"] = code_challenge
            params["code_challenge_method"] = "s256"
        return f"{self._auth_base_url}/authorize?{urlencode(params)}"

    async def exchange_code_for_session(
        self,
        *,
        code: str,
        code_verifier: str,
    ) -> dict[str, Any]:
        """Exchange a one-time OAuth authorization code using its PKCE verifier."""
        return await self._post(
            "/token?grant_type=pkce",
            {"auth_code": code, "code_verifier": code_verifier},
        )
