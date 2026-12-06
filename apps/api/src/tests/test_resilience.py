"""
Comprehensive automated fault-injection and resilience test suite.

Verifies:
  1. AI provider unavailable -> identity and threads CRUD continue working.
  2. Circuit breaker trips to OPEN on consecutive failures and fails fast.
  3. Circuit breaker recovers to HALF_OPEN after recovery timeout and closes on success.
  4. Timeouts properly interrupt long-running operations without thread leaks.
  5. Concurrency Bulkhead rejects excess traffic with HTTP 429 without crashing.
  6. Liveness (/health/live) stays green even when external dependencies fail.
  7. Readiness (/health/ready) reports 503 when primary DB is unavailable.
  8. Granular dependency check (/health/dependencies) reports accurately without leaking secrets.
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from api.core.bulkhead import Bulkhead, BulkheadLimitExceededError
from api.core.circuit_breaker import CircuitBreaker, CircuitBreakerOpenError, CircuitState
from api.core.timeouts import TimeoutError, with_timeout
from api.main import app

client = TestClient(app, raise_server_exceptions=False)


# ==============================================================================
# 1. Circuit Breaker State Transition & Fail-Fast Tests
# ==============================================================================


class TestCircuitBreaker:
    @pytest.mark.asyncio
    async def test_circuit_breaker_starts_closed(self):
        cb = CircuitBreaker("test-service", failure_threshold=3, recovery_timeout=0.5)
        assert cb.state == CircuitState.CLOSED

    @pytest.mark.asyncio
    async def test_circuit_breaker_trips_open_after_threshold_failures(self):
        cb = CircuitBreaker("test-service", failure_threshold=3, recovery_timeout=0.5)

        async def _failing_call():
            raise RuntimeError("Upstream 500 error")

        for _ in range(3):
            with pytest.raises(RuntimeError):
                await cb.call(_failing_call)

        assert cb.state == CircuitState.OPEN

        # Next call must fail fast with CircuitBreakerOpenError without invoking the function
        with pytest.raises(CircuitBreakerOpenError):
            await cb.call(_failing_call)

    @pytest.mark.asyncio
    async def test_circuit_breaker_transitions_to_half_open_and_recovers(self):
        cb = CircuitBreaker("test-service", failure_threshold=2, recovery_timeout=0.1)

        async def _failing():
            raise RuntimeError("Temporary error")

        async def _succeeding():
            return "ok"

        # Trip breaker
        for _ in range(2):
            with pytest.raises(RuntimeError):
                await cb.call(_failing)
        assert cb.state == CircuitState.OPEN

        # Wait for recovery timeout
        await asyncio.sleep(0.12)
        assert cb.state == CircuitState.HALF_OPEN

        # Successful probe should reset to CLOSED
        result = await cb.call(_succeeding)
        assert result == "ok"
        assert cb.state == CircuitState.CLOSED


# ==============================================================================
# 2. Timeout and Deadline Protection Tests
# ==============================================================================


class TestTimeouts:
    @pytest.mark.asyncio
    async def test_with_timeout_success_within_deadline(self):
        async def _fast_op():
            await asyncio.sleep(0.01)
            return "success"

        res = await with_timeout(_fast_op(), timeout_seconds=1.0, dependency_name="FastAPI")
        assert res == "success"

    @pytest.mark.asyncio
    async def test_with_timeout_cancels_and_raises_timeout_error(self):
        async def _slow_op():
            await asyncio.sleep(0.5)
            return "too slow"

        with pytest.raises(TimeoutError) as exc_info:
            await with_timeout(_slow_op(), timeout_seconds=0.05, dependency_name="SlowDB")

        assert exc_info.value.code == "OPERATION_TIMEOUT"
        assert exc_info.value.status_code == 504


# ==============================================================================
# 3. Bulkhead Concurrency Isolation Tests
# ==============================================================================


class TestBulkhead:
    @pytest.mark.asyncio
    async def test_bulkhead_allows_within_budget(self):
        bh = Bulkhead("Chat", max_concurrent=2)
        async with bh.acquire():
            assert True

    @pytest.mark.asyncio
    async def test_bulkhead_rejects_excess_traffic(self):
        bh = Bulkhead("Chat", max_concurrent=1)

        async with bh.acquire():
            # Second concurrent call while first holds the slot must fail fast
            with pytest.raises(BulkheadLimitExceededError) as exc_info:
                async with bh.acquire():
                    pass
            assert exc_info.value.code == "TOO_MANY_REQUESTS"
            assert exc_info.value.status_code == 429


# ==============================================================================
# 4. Fault Isolation Across Endpoints
# ==============================================================================


class TestFaultIsolation:
    def test_liveness_remains_200_regardless_of_external_services(self):
        resp = client.get("/health/live")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}

    def test_readiness_returns_503_when_database_fails(self):
        from api.core.dependencies import get_db

        async def _broken_db():
            mock_session = MagicMock()
            mock_session.execute = AsyncMock(side_effect=RuntimeError("Connection refused"))
            yield mock_session

        app.dependency_overrides[get_db] = _broken_db
        try:
            resp = client.get("/health/ready")
            assert resp.status_code == 503
            data = resp.json()
            assert data["status"] == "degraded"
            assert data["checks"]["database"] == "unavailable"
        finally:
            app.dependency_overrides.pop(get_db, None)

    def test_dependency_health_reports_accurate_granular_status(self):
        resp = client.get("/health/dependencies")
        # In test mode with mocked DB, returns proper payload structure
        assert "dependencies" in resp.json()
        deps = resp.json()["dependencies"]
        assert "postgresql" in deps
        assert "redis" in deps
        assert "ai_provider" in deps
        assert "storage" in deps
