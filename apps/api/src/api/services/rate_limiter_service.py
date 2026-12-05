"""
Redis distributed rate limiter for GilaniAI.

Features:
- East Africa Time (EAT, UTC+3) daily boundary alignment.
- Atomic sliding/fixed window counters per user and action.
- Plan-aware quotas (free vs pro vs wallet token fallback).
- Returns 429 Too Many Requests with standard Retry-After header.
- Atomic refund mechanism for pre-generation failures.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from redis.asyncio import Redis

from api.core.errors import RateLimitError

logger = logging.getLogger(__name__)

# East Africa Time is UTC+3
EAT_TIMEZONE = timezone(timedelta(hours=3))

# Plan limits
PLAN_LIMITS: dict[str, dict[str, int]] = {
    "free": {
        "messages": 10,
        "quizzes": 2,
        "planners": 2,
        "notes": 2,
    },
    "pro": {
        "messages": 50,
        "quizzes": 10,
        "planners": 10,
        "notes": 5,
    },
}


def get_eat_midnight_seconds() -> tuple[str, int]:
    """
    Returns the current EAT date string (YYYY-MM-DD) and seconds remaining until next EAT midnight.
    """
    now_eat = datetime.now(EAT_TIMEZONE)
    date_str = now_eat.strftime("%Y-%m-%d")

    # Next midnight in EAT
    tomorrow = (now_eat + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    seconds_until_midnight = max(1, int((tomorrow - now_eat).total_seconds()))
    return date_str, seconds_until_midnight


class RateLimiterService:
    """Redis-backed atomic rate limiter aligned to EAT midnight."""

    def __init__(self, redis: Redis | None) -> None:
        self._redis = redis

    async def check_and_consume(
        self,
        user_id: uuid.UUID,
        action: str,  # messages, quizzes, planners, notes
        plan_key: str = "free",
        cost: int = 1,
    ) -> tuple[bool, int, int]:
        """
        Atomically check and consume quota for an action.
        Returns: (allowed, remaining, resets_in_seconds)
        """
        date_str, expire_secs = get_eat_midnight_seconds()
        limit = PLAN_LIMITS.get(plan_key, PLAN_LIMITS["free"]).get(action, 10)

        if self._redis is None:
            # Fallback if redis temporarily unavailable — fail open with max
            return True, limit - cost, expire_secs

        key = f"ratelimit:{user_id}:{action}:{date_str}"
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.incrby(key, cost)
            pipe.expire(key, expire_secs + 3600)  # buffer
            results = await pipe.execute()

        current_usage = int(results[0])
        if current_usage > limit:
            # Over limit, reject
            raise RateLimitError(
                f"Daily {action} limit exceeded for {plan_key} plan. "
                f"Used {current_usage}/{limit}. Resets at midnight EAT."
            )

        remaining = max(0, limit - current_usage)
        return True, remaining, expire_secs

    async def get_usage_status(
        self,
        user_id: uuid.UUID,
        plan_key: str = "free",
    ) -> dict[str, Any]:
        """Get live status for all action quotas today."""
        date_str, expire_secs = get_eat_midnight_seconds()
        limits = PLAN_LIMITS.get(plan_key, PLAN_LIMITS["free"])

        status: dict[str, Any] = {
            "plan": plan_key,
            "resets_in_seconds": expire_secs,
        }

        for action, limit in limits.items():
            current = 0
            if self._redis is not None:
                key = f"ratelimit:{user_id}:{action}:{date_str}"
                val = await self._redis.get(key)
                if val:
                    try:
                        current = int(val)
                    except ValueError:
                        current = 0

            status[f"daily_{action}_limit"] = limit
            status[f"daily_{action}_remaining"] = max(0, limit - current)

        return status

    async def refund(
        self,
        user_id: uuid.UUID,
        action: str,
        amount: int = 1,
    ) -> None:
        """Atomically refund tokens/requests on pre-generation failures."""
        if self._redis is None:
            return
        date_str, _ = get_eat_midnight_seconds()
        key = f"ratelimit:{user_id}:{action}:{date_str}"
        try:
            await self._redis.decrby(key, amount)
        except Exception as exc:
            logger.warning("Failed to refund rate limit: %s", exc)
