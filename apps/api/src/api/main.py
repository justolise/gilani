from contextlib import asynccontextmanager

import redis.asyncio as redis
from fastapi import FastAPI
from sqlalchemy import text

from api.api.v1.health import router as health_router
from api.core.config import settings
from api.db.session import engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    redis_client = redis.from_url(settings.redis_url)

    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

        await redis_client.ping()

        app.state.redis = redis_client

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

app.include_router(health_router, prefix="/api/v1")
