from contextlib import asynccontextmanager

import redis.asyncio as redis
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.api.v1.chat import router as chat_router
from api.api.v1.health import router as health_router
from api.api.v1.me import router as me_router
from api.api.v1.notes import notes_router
from api.api.v1.threads import router as threads_router
from api.core.config import settings
from api.core.errors import RequestIDMiddleware, register_exception_handlers
from api.db.session import engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    redis_client = redis.from_url(settings.redis_url)
    app.state.redis = redis_client
    try:
        yield
    finally:
        await redis_client.aclose()
        await engine.dispose()


app = FastAPI(
    title=settings.app_name,
    description="Backend API for GilaniAI",
    version=settings.app_version,
    debug=settings.debug,
    lifespan=lifespan,
)

app.add_middleware(RequestIDMiddleware)
if settings.allowed_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

register_exception_handlers(app)

# Root liveness/readiness (/healthz, /readyz) and Phase 1 /api/v1/health compatibility
app.include_router(health_router)
app.include_router(health_router, prefix="/api/v1")

# Versioned business API (/v1)
app.include_router(me_router, prefix="/v1")
app.include_router(threads_router, prefix="/v1")
app.include_router(chat_router, prefix="/v1")
app.include_router(notes_router, prefix="/v1")
