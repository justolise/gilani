from __future__ import annotations

import asyncio
from typing import Any, cast

import pytest
from redis.asyncio import Redis

from api.core import distributed_circuit_breaker
from api.core.circuit_breaker import CircuitBreakerOpenError
from api.core.distributed_circuit_breaker import DistributedCircuitBreaker


class SharedFakeRedis:
    """Small atomic Redis-eval fake used to test coordination between breaker objects."""

    def __init__(self) -> None:
        self.hashes: dict[str, dict[str, str]] = {}
        self.values: dict[str, str] = {}
        self.lock = asyncio.Lock()

    async def eval(self, script: str, numkeys: int, *args: Any) -> list[Any] | int:
        keys = args[:numkeys]
        argv = args[numkeys:]
        async with self.lock:
            if script == distributed_circuit_breaker._ACQUIRE_SCRIPT:
                state_key, probe_key = keys
                now_ms, recovery_ms, token, _lease_ms = map(str, argv)
                record = self.hashes.setdefault(state_key, {})
                state = record.get("state", "CLOSED")
                failures = int(record.get("failures", "0"))
                opened_at = int(record.get("opened_at", "0"))
                remaining = int(recovery_ms) - (int(now_ms) - opened_at)
                if state == "OPEN":
                    if remaining > 0:
                        return [0, state.encode(), failures, remaining]
                    state = "HALF_OPEN"
                    record["state"] = state
                if state == "HALF_OPEN":
                    if probe_key in self.values:
                        return [0, state.encode(), failures, 0]
                    self.values[probe_key] = token
                return [1, state.encode(), failures, 0]

            if script == distributed_circuit_breaker._FAILURE_SCRIPT:
                state_key, probe_key = keys
                threshold, now_ms, token = map(str, argv)
                record = self.hashes.setdefault(state_key, {})
                if token and token != "closed" and self.values.get(probe_key) != token:
                    return 0
                failures = int(record.get("failures", "0")) + 1
                record["failures"] = str(failures)
                if record.get("state", "CLOSED") == "HALF_OPEN" or failures >= int(threshold):
                    record["state"] = "OPEN"
                    record["opened_at"] = now_ms
                if token and self.values.get(probe_key) == token:
                    del self.values[probe_key]
                return failures

            if script == distributed_circuit_breaker._SUCCESS_SCRIPT:
                state_key, probe_key = keys
                (token,) = argv
                if (
                    token == "closed"
                    and self.hashes.get(state_key, {}).get("state", "CLOSED") != "CLOSED"
                ):
                    return 0
                if token and token != "closed" and self.values.get(probe_key) != token:
                    return 0
                if token and token != "closed":
                    del self.values[probe_key]
                record = self.hashes.setdefault(state_key, {})
                record["state"] = "CLOSED"
                record["failures"] = "0"
                record.pop("opened_at", None)
                return 1

            if script == distributed_circuit_breaker._RELEASE_SCRIPT:
                (probe_key,) = keys
                (token,) = argv
                if token and self.values.get(probe_key) == token:
                    del self.values[probe_key]
                    return 1
                return 0

        raise AssertionError("Unexpected Redis script")


@pytest.mark.asyncio
async def test_two_breaker_instances_share_half_open_probe_lock() -> None:
    redis = SharedFakeRedis()
    redis_client = cast(Redis, redis)
    first = DistributedCircuitBreaker(
        "ai:gemini", redis_client, failure_threshold=1, recovery_timeout=0
    )
    second = DistributedCircuitBreaker(
        "ai:gemini", redis_client, failure_threshold=1, recovery_timeout=0
    )

    assert await first.acquire_permission() == "closed"
    await first.record_failure(RuntimeError("provider unavailable"))

    probe_token = await first.acquire_permission()
    assert probe_token is not None

    with pytest.raises(CircuitBreakerOpenError):
        await second.acquire_permission()

    await first.record_success(probe_token)
    assert await second.acquire_permission() == "closed"


@pytest.mark.asyncio
async def test_probe_lock_is_released_when_stream_is_cancelled() -> None:
    redis = SharedFakeRedis()
    redis_client = cast(Redis, redis)
    first = DistributedCircuitBreaker(
        "ai:gemini", redis_client, failure_threshold=1, recovery_timeout=0
    )
    second = DistributedCircuitBreaker(
        "ai:gemini", redis_client, failure_threshold=1, recovery_timeout=0
    )

    await first.acquire_permission()
    await first.record_failure(RuntimeError("provider unavailable"))
    probe_token = await first.acquire_permission()
    assert probe_token is not None

    await first.release_probe(probe_token)
    next_probe = await second.acquire_permission()
    assert next_probe is not None


@pytest.mark.asyncio
async def test_old_closed_request_cannot_close_a_circuit_opened_by_another_worker() -> None:
    redis = SharedFakeRedis()
    redis_client = cast(Redis, redis)
    first = DistributedCircuitBreaker("ai:gemini", redis_client, failure_threshold=1)
    second = DistributedCircuitBreaker("ai:gemini", redis_client, failure_threshold=1)

    old_request_token = await first.acquire_permission()
    assert old_request_token == "closed"
    await second.acquire_permission()
    await second.record_failure(RuntimeError("provider unavailable"))

    await first.record_success(old_request_token)
    with pytest.raises(CircuitBreakerOpenError):
        await second.acquire_permission()



class UnavailableRedis:
    async def eval(self, script: str, numkeys: int, *args: Any) -> Any:
        raise ConnectionError("Redis is unavailable")


@pytest.mark.asyncio
async def test_redis_outage_uses_local_breaker_fallback() -> None:
    redis_client = cast(Redis, UnavailableRedis())
    first = DistributedCircuitBreaker(
        "ai:gemini:redis-outage-test",
        redis_client,
        failure_threshold=1,
        recovery_timeout=60,
    )
    second = DistributedCircuitBreaker(
        "ai:gemini:redis-outage-test",
        redis_client,
        failure_threshold=1,
        recovery_timeout=60,
    )

    permit = await first.acquire_permission()
    assert permit == "local"
    await first.record_failure(RuntimeError("provider unavailable"), permit)

    with pytest.raises(CircuitBreakerOpenError):
        await second.acquire_permission()
