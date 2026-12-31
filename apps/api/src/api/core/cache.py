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
    ) -> None:
        """Store a JSON serializable value or Pydantic model with a TTL."""
        try:
            payload = value.model_dump(mode="json") if isinstance(value, BaseModel) else value
            serialized = json.dumps(payload)
            await self._redis.set(key, serialized, ex=ttl_seconds)
        except Exception as exc:
            logger.warning("Cache set error for key=%s: %s", key, exc)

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
