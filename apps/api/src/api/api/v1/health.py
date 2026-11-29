import asyncio

from fastapi import APIRouter, Depends, Response, status
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.dependencies import get_db, get_redis

router = APIRouter()


@router.get("/healthz", tags=["health"])
async def liveness() -> dict[str, str]:
    """Process liveness check — does not call external dependencies."""
    return {"status": "ok"}


@router.get("/readyz", tags=["health"])
async def readiness(
    response: Response,
    db: AsyncSession = Depends(get_db),
    redis_client: Redis = Depends(get_redis),
) -> dict[str, object]:
    """
    Bounded readiness check for database and Redis.
    Never exposes secrets, internal hostnames, or raw connection errors.
    """
    checks: dict[str, str] = {"database": "unavailable", "redis": "unavailable"}

    try:
        await asyncio.wait_for(db.execute(text("SELECT 1")), timeout=2.0)
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "unavailable"

    try:
        pong = await asyncio.wait_for(redis_client.ping(), timeout=2.0)  # type: ignore[arg-type]
        if pong:
            checks["redis"] = "ok"
    except Exception:
        checks["redis"] = "unavailable"

    all_ready = all(value == "ok" for value in checks.values())
    if not all_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return {"status": "ready" if all_ready else "degraded", "checks": checks}


@router.get("/health")
async def health_check() -> dict[str, str]:
    """Legacy liveness alias kept for Phase 1 compatibility."""
    return {"status": "ok"}


@router.get("/health/redis")
async def redis_health_check(redis_client: Redis = Depends(get_redis)) -> dict[str, str]:
    response = await redis_client.ping()  # type: ignore[misc]
    return {"redis": "ok" if response else "unavailable"}


@router.get("/health/database")
async def database_health_check(db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    await db.execute(text("SELECT 1"))
    return {"database": "ok"}
