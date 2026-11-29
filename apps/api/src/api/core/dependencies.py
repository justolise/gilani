import uuid

from fastapi import Depends, Request
from redis.asyncio import Redis

from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.db.session import get_db as get_db_session


def get_redis(request: Request) -> Redis | None:
    return getattr(request.app.state, "redis", None)


async def get_db():
    async for session in get_db_session():
        yield session


async def get_current_user_id(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> uuid.UUID:
    return principal.user_id
