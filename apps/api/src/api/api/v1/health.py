from fastapi import APIRouter, Depends
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.dependencies import get_db, get_redis

router = APIRouter()


@router.get("/health")
async def health_check():
    return {"status": "ok"}


@router.get("/health/redis")
async def redis_health_check(redis_client: Redis = Depends(get_redis)):
    response = await redis_client.ping()
    return {"redis": "ok" if response else "unavailable"}


@router.get("/health/database")
async def database_health_check(db: AsyncSession = Depends(get_db)):
    await db.execute(text("SELECT 1"))
    return {"database": "ok"}
