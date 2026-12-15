"""Redis-coordinated circuit breaker for multi-worker API deployments.

Redis is the source of truth when available. If Redis is unavailable, the breaker
falls back to the existing process-local breaker so an infrastructure cache outage
does not automatically take the AI service offline. Rate limiting remains separately
fail-closed in production.
"""

from __future__ import annotations

import logging
import time
import uuid

from redis.asyncio import Redis

from api.core.circuit_breaker import CircuitBreaker, CircuitBreakerOpenError, CircuitState

logger = logging.getLogger(__name__)
_LOCAL_BREAKERS: dict[str, CircuitBreaker] = {}

_ACQUIRE_SCRIPT = """
local state = redis.call('HGET', KEYS[1], 'state') or 'CLOSED'
local failures = tonumber(redis.call('HGET', KEYS[1], 'failures') or '0')
local opened_at = tonumber(redis.call('HGET', KEYS[1], 'opened_at') or '0')
local now_ms = tonumber(ARGV[1])
local recovery_ms = tonumber(ARGV[2])

if state == 'OPEN' then
    local remaining = recovery_ms - (now_ms - opened_at)
    if remaining > 0 then
        return {0, state, failures, remaining}
    end
    state = 'HALF_OPEN'
    redis.call('HSET', KEYS[1], 'state', state)
end

if state == 'HALF_OPEN' then
    local acquired = redis.call('SET', KEYS[2], ARGV[3], 'NX', 'PX', ARGV[4])
    if not acquired then
        return {0, state, failures, 0}
    end
end

return {1, state, failures, 0}
"""

_SUCCESS_SCRIPT = """
local token = ARGV[1]
local state = redis.call('HGET', KEYS[1], 'state') or 'CLOSED'
if token == 'closed' then
    if state ~= 'CLOSED' then
        return 0
    end
else
    if token == '' or redis.call('GET', KEYS[2]) ~= token then
        return 0
    end
    redis.call('DEL', KEYS[2])
end
redis.call('HSET', KEYS[1], 'state', 'CLOSED', 'failures', 0)
redis.call('HDEL', KEYS[1], 'opened_at')
return 1
"""

_FAILURE_SCRIPT = """
local state = redis.call('HGET', KEYS[1], 'state') or 'CLOSED'
local threshold = tonumber(ARGV[1])
local now_ms = ARGV[2]
local token = ARGV[3]

if token ~= '' and token ~= 'closed' and redis.call('GET', KEYS[2]) ~= token then
    return 0
end
local failures = redis.call('HINCRBY', KEYS[1], 'failures', 1)
if state == 'HALF_OPEN' or failures >= threshold then
    redis.call('HSET', KEYS[1], 'state', 'OPEN', 'opened_at', now_ms)
end
if token ~= '' and token ~= 'closed' then
    redis.call('DEL', KEYS[2])
end
return failures
"""

_RELEASE_SCRIPT = """
local token = ARGV[1]
if token ~= '' and redis.call('GET', KEYS[1]) == token then
    return redis.call('DEL', KEYS[1])
end
return 0
"""


class DistributedCircuitBreaker:
    """Atomic Redis circuit breaker shared by all workers using the same Redis."""

    def __init__(
        self,
        name: str,
        redis_client: Redis | None,
        failure_threshold: int = 5,
        recovery_timeout: float = 30.0,
        probe_lease_seconds: int = 300,
    ) -> None:
        self.name = name
        self._redis = redis_client
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.probe_lease_seconds = probe_lease_seconds
        self._state_key = f"gilani:ai:circuit:{name}"
        self._probe_key = f"{self._state_key}:probe"
        # Provider wrappers are created per request, so keep the fallback breaker
        # in a process-level registry rather than resetting it for every request.
        self._local = _LOCAL_BREAKERS.setdefault(
            name,
            CircuitBreaker(name, failure_threshold, recovery_timeout),
        )

    @property
    def state(self) -> CircuitState:
        """Expose local fallback state for diagnostics and unit tests."""
        return self._local.state

    @staticmethod
    def should_count_failure(exc: Exception) -> bool:
        return CircuitBreaker.should_count_failure(exc)

    async def acquire_permission(self) -> str | None:
        """Acquire a request permit; return a lease token for a half-open probe."""
        if self._redis is None:
            self._local.acquire_permission()
            return "local-probe" if self._local.state == CircuitState.HALF_OPEN else "local"

        token = uuid.uuid4().hex
        try:
            result = await self._redis.eval(
                _ACQUIRE_SCRIPT,
                2,
                self._state_key,
                self._probe_key,
                int(time.time() * 1000),
                int(self.recovery_timeout * 1000),
                token,
                self.probe_lease_seconds * 1000,
            )
            allowed = int(result[0]) == 1
            if not allowed:
                remaining_ms = max(0, int(result[3]))
                raise CircuitBreakerOpenError(self.name, remaining_ms / 1000)
            state = result[1].decode() if isinstance(result[1], bytes) else str(result[1])
            return token if state == "HALF_OPEN" else "closed"
        except CircuitBreakerOpenError:
            raise
        except Exception as exc:
            logger.warning(
                "Redis circuit breaker unavailable for %s; using local fallback: %s",
                self.name,
                exc,
            )
            self._local.acquire_permission()
            return "local-probe" if self._local.state == CircuitState.HALF_OPEN else "local"

    async def record_success(self, probe_token: str | None = None) -> None:
        if self._redis is None or probe_token in {"local-probe", "local"}:
            self._local.record_success()
            return
        try:
            await self._redis.eval(
                _SUCCESS_SCRIPT,
                2,
                self._state_key,
                self._probe_key,
                probe_token or "",
            )
        except Exception as exc:
            logger.warning("Redis circuit success update failed for %s: %s", self.name, exc)
            self._local.record_success()

    async def record_failure(
        self,
        exc: Exception,
        probe_token: str | None = None,
    ) -> None:
        if self._redis is None or probe_token in {"local-probe", "local"}:
            self._local.record_failure(exc)
            return
        try:
            await self._redis.eval(
                _FAILURE_SCRIPT,
                2,
                self._state_key,
                self._probe_key,
                self.failure_threshold,
                int(time.time() * 1000),
                probe_token or "",
            )
        except Exception as redis_exc:
            logger.warning("Redis circuit failure update failed for %s: %s", self.name, redis_exc)
            self._local.record_failure(exc)

    async def release_probe(self, probe_token: str | None = None) -> None:
        if not probe_token:
            return
        if probe_token in {"local-probe", "local"} or self._redis is None:
            self._local.release_probe()
            return
        try:
            await self._redis.eval(_RELEASE_SCRIPT, 1, self._probe_key, probe_token)
        except Exception as exc:
            logger.warning("Redis probe release failed for %s: %s", self.name, exc)
            self._local.release_probe()
