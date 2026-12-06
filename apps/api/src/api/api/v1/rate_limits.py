"""
Rate limits status and usage endpoints (/v1/rate-limits).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, status
from redis.asyncio import Redis

from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db, get_redis
from api.db.repositories.commerce_repository import CommerceRepository
from api.schemas.commerce import RateLimitStatusResponse
from api.services.rate_limiter_service import RateLimiterService

router = APIRouter(prefix="/rate-limits", tags=["rate-limits"])


@router.get(
    "/status",
    response_model=RateLimitStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Get user rate limit usage and quota",
    description=(
        "Returns remaining daily quota for messages, quizzes, planners,"
        " and notes aligned to EAT midnight."
    ),
)
async def get_rate_limit_status(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Any = Depends(get_db),
    redis: Redis | None = Depends(get_redis),
) -> Any:
    commerce_repo = CommerceRepository(db)
    sub = await commerce_repo.get_active_subscription(principal.user_id)
    plan_key = sub.plan_key if sub else "free"

    service = RateLimiterService(redis=redis)
    return await service.get_usage_status(user_id=principal.user_id, plan_key=plan_key)
