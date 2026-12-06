"""
Redis distributed rate limiter for GilaniAI (with in-memory fallback).

Features:
- East Africa Time (EAT, UTC+3) daily boundary alignment.
- Atomic sliding/fixed window counters per user and action.
- Plan-aware quotas (free vs pro).
- Returns 429 Too Many Requests via RateLimitError.
- Atomic refund mechanism for pre-generation failures.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.errors import RateLimitError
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

# Process-local fallback counters used when Redis is unavailable (e.g. local dev)
_memory_counters: dict[tuple[str, str, str], int] = {}
_memory_lock = asyncio.Lock()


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
    """Redis-backed atomic rate limiter aligned to EAT midnight (with in-memory fallback)."""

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
            mem_key = (str(user_id), action, date_str)
            async with _memory_lock:
                # Prune stale date keys occasionally
                if len(_memory_counters) > 4096:
                    stale = [k for k in _memory_counters if k[2] != date_str]
                    for k in stale:
                        _memory_counters.pop(k, None)
                current_usage = _memory_counters.get(mem_key, 0) + cost
                if current_usage > limit:
                    raise RateLimitError(
                        f"Daily {action} limit exceeded for {plan_key} plan. "
                        f"Used {limit}/{limit}. Resets at midnight EAT."
                    )
                _memory_counters[mem_key] = current_usage
            return True, max(0, limit - current_usage), expire_secs

        key = f"ratelimit:{user_id}:{action}:{date_str}"
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.incrby(key, cost)
            pipe.expire(key, expire_secs + 3600)
            results = await pipe.execute()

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
        }

        for action, limit in limits.items():
            current = 0
            if self._redis is None:
                current = _memory_counters.get((str(user_id), action, date_str), 0)
            else:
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
        """Atomically refund requests on pre-generation failures."""
        date_str, _ = get_eat_midnight_seconds()
        if self._redis is None:
            mem_key = (str(user_id), action, date_str)
            async with _memory_lock:
                cur = _memory_counters.get(mem_key, 0)
                _memory_counters[mem_key] = max(0, cur - amount)
            return

        key = f"ratelimit:{user_id}:{action}:{date_str}"
        try:
            await self._redis.decrby(key, amount)
        except Exception as exc:
            logger.warning("Failed to refund rate limit: %s", exc)
