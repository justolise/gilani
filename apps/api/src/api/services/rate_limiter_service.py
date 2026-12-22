"""
Redis distributed rate limiter for GilaniAI.

Features:
- East Africa Time (EAT, UTC+3) daily boundary alignment.
- Atomic sliding/fixed window counters per user and action.
- Plan-aware quotas (free vs pro).
- Returns 429 Too Many Requests via RateLimitError.
- Atomic refund mechanism for pre-generation failures.
- Explicit outage policy: fails closed (503 ServiceUnavailableError) when Redis
  is unreachable or missing in production. Never uses process-local memory
  counters as a multi-instance fallback.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.config import settings
from api.core.errors import RateLimitError, ServiceUnavailableError
from api.db.repositories.commerce_repository import CommerceRepository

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

    tomorrow = (now_eat + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    seconds_until_midnight = max(1, int((tomorrow - now_eat).total_seconds()))
    return date_str, seconds_until_midnight


async def resolve_user_plan_key(db: AsyncSession, user_id: uuid.UUID) -> str:
    """Resolve active subscription plan key ('free' or 'pro') for a user."""
    try:
        sub = await CommerceRepository(db).get_active_subscription(user_id)
        plan_key = getattr(sub, "plan_key", None)
        if isinstance(plan_key, str) and plan_key in PLAN_LIMITS:
            return plan_key
    except Exception:
        pass
    return "free"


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
        reservation_date: str | None = None,
    ) -> tuple[bool, int, int]:
        """
        Atomically check and consume quota for an action.
        Returns: (allowed, remaining, resets_in_seconds)

        Outage policy:
        - In production, a missing Redis client fails closed with 503.
        - In non-production with Redis unconfigured (None), bypasses with a warning
          for local/unit-test ergonomics without maintaining process-local counters.
        - If a configured Redis client fails mid-request, fails closed with 503.
        """
        current_date, expire_secs = get_eat_midnight_seconds()
        date_str = reservation_date or current_date
        limit = PLAN_LIMITS.get(plan_key, PLAN_LIMITS["free"]).get(action, 10)

        if self._redis is None:
            if settings.environment.lower() == "production":
                logger.error(
                    "Redis unavailable in production during rate limit check for %s", action
                )
                raise ServiceUnavailableError(
                    "Rate limiting service is temporarily unavailable. Please try again shortly."
                )
            logger.warning(
                "Redis client is None in %s environment; skipping distributed rate limit for %s",
                settings.environment,
                action,
            )
            return True, limit, expire_secs

        key = f"ratelimit:{user_id}:{action}:{date_str}"
        try:
            async with self._redis.pipeline(transaction=True) as pipe:
                pipe.incrby(key, cost)
                pipe.expire(key, expire_secs + 3600)
                results = await pipe.execute()
        except Exception as exc:
            logger.error("Redis rate limit check failed for %s: %s", action, exc)
            raise ServiceUnavailableError(
                "Rate limiting service is temporarily unavailable. Please try again shortly."
            ) from exc

        current_usage = int(results[0])
        if current_usage > limit:
            try:
                await self._redis.decrby(key, cost)
            except Exception:
                pass
            raise RateLimitError(
                f"Daily {action} limit exceeded for {plan_key} plan. "
                f"Used {limit}/{limit}. Resets at midnight EAT."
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
            "available": True,
        }

        def unavailable_status() -> dict[str, Any]:
            status["available"] = False
            for action, limit in limits.items():
                status[f"daily_{action}_limit"] = limit
                status[f"daily_{action}_remaining"] = limit
            return status

        if self._redis is None:
            if settings.environment == "production":
                raise ServiceUnavailableError(
                    "Daily usage status is temporarily unavailable. Please try again shortly."
                )
            logger.warning("Redis unavailable while reading rate limit usage status")
            return unavailable_status()

        for action, limit in limits.items():
            key = f"ratelimit:{user_id}:{action}:{date_str}"
            try:
                val = await self._redis.get(key)
                current = int(val) if val else 0
            except Exception as exc:
                logger.exception("Failed to read rate limit status for %s", action)
                if settings.environment == "production":
                    raise ServiceUnavailableError(
                        "Daily usage status is temporarily unavailable. Please try again shortly."
                    ) from exc
                return unavailable_status()

            status[f"daily_{action}_limit"] = limit
            status[f"daily_{action}_remaining"] = max(0, limit - current)

        return status

    async def refund(
        self,
        user_id: uuid.UUID,
        action: str,
        amount: int = 1,
        reservation_date: str | None = None,
    ) -> None:
        """Atomically refund requests on pre-generation failures."""
        if self._redis is None:
            return

        # Refund the day on which the reservation was made. A slow generation
        # can cross EAT midnight; refunding today's key would corrupt tomorrow's
        # quota and leave yesterday's reservation charged.
        date_str = reservation_date or get_eat_midnight_seconds()[0]
        key = f"ratelimit:{user_id}:{action}:{date_str}"
        try:
            await self._redis.decrby(key, amount)
        except Exception as exc:
            logger.warning("Failed to refund rate limit: %s", exc)
