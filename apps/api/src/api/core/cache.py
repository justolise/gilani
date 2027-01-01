"""
Enterprise Redis caching layer for GilaniAI Beta.

Provides:
  - Cache aside pattern with TTL
  - Cache invalidation by key and prefix
  - JSON serialization of domain objects
  - Graceful degradation (transparent passthrough if Redis is unreachable)
"""

from __future__ import annotations

import json
import logging
from typing import Any, TypeVar

import redis.asyncio as aioredis
from pydantic import BaseModel

logger = logging.getLogger(__name__)

T = TypeVar("T")


class CacheService:
    """
    Centralized caching service designed to shield PostgreSQL from repetitive reads
    and scale beyond 500k active users.
    """

    def __init__(self, redis_client: aioredis.Redis) -> None:
        self._redis = redis_client

    async def get_json(self, key: str) -> dict[str, Any] | list[Any] | None:
        """Fetch and deserialize a JSON cached payload."""
        try:
            val = await self._redis.get(key)
            if val is None:
                return None
            return json.loads(val)  # type: ignore[no-any-return]
        except Exception as exc:
            logger.warning("Cache get error for key=%s: %s", key, exc)
            return None

    async def set_json(
        self,
        key: str,
        value: dict[str, Any] | list[Any] | BaseModel,
        *,
        ttl_seconds: int = 300,
    ) -> bool:
        """Store a JSON value and report whether Redis accepted the write."""
        try:
            payload = value.model_dump(mode="json") if isinstance(value, BaseModel) else value
            serialized = json.dumps(payload)
            await self._redis.set(key, serialized, ex=ttl_seconds)
            return True
        except Exception as exc:
            logger.warning("Cache set error for key=%s: %s", key, exc)
            return False

    async def set_json_if_absent(
        self,
        key: str,
        value: dict[str, Any] | list[Any],
        *,
        ttl_seconds: int,
    ) -> bool | None:
        """Atomically create a short-lived key; None means Redis was unavailable."""
        try:
            return bool(await self._redis.set(key, json.dumps(value), ex=ttl_seconds, nx=True))
        except Exception as exc:
            logger.warning("Cache set-if-absent error for key=%s: %s", key, exc)
            return None

    async def compare_and_delete_json_field(
        self, key: str, field: str, expected: str
    ) -> bool | None:
        """Atomically compare one JSON field and consume the key on a match."""
        script = """
        local value = redis.call('GET', KEYS[1])
        if not value then return 0 end
        local ok, decoded = pcall(cjson.decode, value)
        if not ok or decoded[ARGV[1]] ~= ARGV[2] then return 0 end
        redis.call('DEL', KEYS[1])
        return 1
        """
        try:
            result = await self._redis.eval(script, 1, key, field, expected)
            return bool(result)
        except Exception as exc:
            logger.warning("Cache compare-and-delete error for key=%s: %s", key, exc)
            return None

    async def increment_counter(self, key: str, *, ttl_seconds: int) -> int | None:
        """Atomically increment a counter and set its expiry on first use."""
        try:
            value = await self._redis.incr(key)
            if value == 1:
                await self._redis.expire(key, ttl_seconds)
            return int(value)
        except Exception as exc:
            logger.warning("Cache counter error for key=%s: %s", key, exc)
            return None

    async def get_json_required(self, key: str) -> dict[str, Any] | list[Any] | None:
        """Fetch JSON without swallowing Redis errors for security-sensitive flows."""
        val = await self._redis.get(key)
        if val is None:
            return None
        return json.loads(val)  # type: ignore[no-any-return]

    async def set_json_required(
        self,
        key: str,
        value: dict[str, Any] | list[Any] | BaseModel,
        *,
        ttl_seconds: int = 300,
    ) -> None:
        """Store JSON and propagate Redis errors when durability is required."""
        payload = value.model_dump(mode="json") if isinstance(value, BaseModel) else value
        await self._redis.set(key, json.dumps(payload), ex=ttl_seconds)

    async def delete(self, key: str) -> None:
        """Invalidate a specific cache key."""
        try:
            await self._redis.delete(key)
        except Exception as exc:
            logger.warning("Cache delete error for key=%s: %s", key, exc)

    async def delete_prefix(self, prefix: str) -> None:
        """Invalidate all keys matching a prefix (e.g. user session or entity changes)."""
        try:
            keys: list[bytes] = []
            async for k in self._redis.scan_iter(match=f"{prefix}*"):
                keys.append(k)
            if keys:
                await self._redis.delete(*keys)
        except Exception as exc:
            logger.warning("Cache delete_prefix error for prefix=%s: %s", prefix, exc)
