from contextlib import asynccontextmanager
from urllib.parse import parse_qsl, urlencode

import redis.asyncio as redis
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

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


class SensitiveQueryRedactionMiddleware(BaseHTTPMiddleware):
    """Remove M-Pesa callback secrets from the ASGI scope before access logging."""

    async def dispatch(self, request: Request, call_next):
        if request.url.path.endswith("/v1/payments/mpesa/callback"):
            raw_query = request.scope.get("query_string", b"").decode("latin-1")
            pairs = parse_qsl(raw_query, keep_blank_values=True)
            tokens = [value for key, value in pairs if key == "token"]
            request.state.mpesa_callback_token = tokens[0] if tokens else None
            safe_pairs = [(key, value) for key, value in pairs if key != "token"]
            request.scope["query_string"] = urlencode(safe_pairs).encode("ascii")
        return await call_next(request)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response


app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RequestIDMiddleware)
app.add_middleware(GZipMiddleware, minimum_size=1000)
if settings.allowed_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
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
