from contextlib import asynccontextmanager
from urllib.parse import parse_qsl, urlencode

import redis.asyncio as redis
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from api.api.router import api_v1_router, health_router
from api.core.config import settings
from api.core.errors import RequestIDMiddleware, register_exception_handlers
from api.core.http_client import close_http_client
from api.core.telemetry import setup_telemetry
from api.db.session import engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    redis_client = redis.from_url(
        settings.redis_url,
        socket_connect_timeout=settings.redis_timeout_seconds,
        socket_timeout=settings.redis_timeout_seconds,
        health_check_interval=30,
    )
    app.state.redis = redis_client
    try:
        yield
    finally:
        await close_http_client()
        await redis_client.aclose()
        await engine.dispose()


app = FastAPI(
    title=settings.app_name,
    description="Backend API for GilaniAI",
    version=settings.app_version,
    debug=settings.debug,
    lifespan=lifespan,
)


class SensitiveQueryRedactionMiddleware:
    """Remove callback and one-time export secrets before access logging."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            path = scope.get("path", "")
            if path.endswith("/v1/payments/mpesa/callback"):
                state_key = "mpesa_callback_token"
            elif path.endswith("/v1/settings/export/archive-download"):
                state_key = "account_export_download_token"
            else:
                state_key = None

            if state_key is not None:
                raw_query = scope.get("query_string", b"").decode("latin-1")
                pairs = parse_qsl(raw_query, keep_blank_values=True)
                tokens = [value for key, value in pairs if key == "token"]
                scope.setdefault("state", {})[state_key] = tokens[0] if tokens else None
                safe_pairs = [(key, value) for key, value in pairs if key != "token"]
                scope["query_string"] = urlencode(safe_pairs).encode("ascii")
        await self.app(scope, receive, send)


class SecurityHeadersMiddleware:
    """Pure ASGI middleware adding baseline security headers without buffering streams."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_security_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.setdefault("X-Content-Type-Options", "nosniff")
                headers.setdefault("X-Frame-Options", "DENY")
                headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
                headers.setdefault(
                    "Permissions-Policy",
                    "camera=(), microphone=(), geolocation=()",
                )
                if settings.environment == "production":
                    headers.setdefault(
                        "Strict-Transport-Security",
                        "max-age=31536000; includeSubDomains",
                    )
            await send(message)

        await self.app(scope, receive, send_with_security_headers)


app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RequestIDMiddleware)
app.add_middleware(GZipMiddleware, minimum_size=1000)
if settings.allowed_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    )

register_exception_handlers(app)
setup_telemetry(app)

# Root liveness/readiness (/healthz, /readyz) and Phase 1 /api/v1/health compatibility
app.include_router(health_router)
# Keep versioned health aliases routable for old clients, but omit them from the
# OpenAPI schema because they duplicate the root health operations there.
app.include_router(health_router, prefix="/api/v1", include_in_schema=False)

# Centralized versioned business API (/v1)
app.include_router(api_v1_router)

app.add_middleware(SensitiveQueryRedactionMiddleware)
