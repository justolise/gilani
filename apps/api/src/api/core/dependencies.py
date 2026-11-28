from fastapi import Request
from redis.asyncio import Redis

from api.db.session import get_db as get_db_session


def get_redis(request: Request) -> Redis:
    return request.app.state.redis


async def get_db():
    async for session in get_db_session():
        yield session
