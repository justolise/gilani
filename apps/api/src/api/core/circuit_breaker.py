"""
In-process circuit breaker for GilaniAI external dependencies.

Features:
  - CLOSED, OPEN, and HALF_OPEN states.
  - Consecutive failure threshold and recovery timeout.
  - One half-open probe at a time per process.
  - Client-side validation/auth/business errors do not count as dependency failures.
  - State is process-local; use a shared store if cross-worker coordination is required.
"""

from __future__ import annotations

import enum
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

from api.core.errors import AppError, RateLimitError

logger = logging.getLogger(__name__)

T = TypeVar("T")


class CircuitState(enum.StrEnum):
    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"


class CircuitBreakerOpenError(AppError):
    """Raised when an operation is attempted while the circuit breaker is OPEN."""

    def __init__(self, dependency_name: str, recovery_time_remaining: float) -> None:
        super().__init__(
            code="SERVICE_UNAVAILABLE",
            message=(
                f"{dependency_name} is temporarily degraded. "
                f"Failing fast. Retry in {int(recovery_time_remaining)}s."
            ),
            status_code=503,
        )


class CircuitBreaker:
    """
    Guards an external dependency against cascading outages.

    Args:
        name: Unique identifier for the dependency (e.g. 'ai:gemini', 'storage:s3').
        failure_threshold: Consecutive dependency failures required to open the breaker.
        recovery_timeout: Seconds to remain OPEN before allowing one HALF_OPEN probe.
    """

    def __init__(
        self,
        name: str,
        failure_threshold: int = 5,
        recovery_timeout: float = 30.0,
    ) -> None:
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout

        self._state: CircuitState = CircuitState.CLOSED
        self._consecutive_failures = 0
        self._last_state_change = time.monotonic()
        self._half_open_probe_in_flight = False

    @property
    def state(self) -> CircuitState:
        now = time.monotonic()
        if self._state == CircuitState.OPEN:
            if now - self._last_state_change >= self.recovery_timeout:
                logger.info(
                    "Circuit breaker [%s] transitioning from OPEN to HALF_OPEN (probing)",
                    self.name,
                )
                self._state = CircuitState.HALF_OPEN
                self._last_state_change = now
        return self._state

    @property
    def recovery_time_remaining(self) -> float:
        if self._state != CircuitState.OPEN:
            return 0.0
        elapsed = time.monotonic() - self._last_state_change
        return max(0.0, self.recovery_timeout - elapsed)

    @staticmethod
    def should_count_failure(exc: Exception) -> bool:
        """Return whether an exception indicates an external dependency failure.

        Provider-originated rate limits count as dependency failures even though
        they use HTTP 429. Other 4xx AppErrors represent caller/business errors.
        """
        if isinstance(exc, RateLimitError):
            return True
        if isinstance(exc, AppError) and exc.status_code < 500:
            return False
        return True

    def acquire_permission(self) -> None:
        """Fail fast when OPEN and allow only one concurrent HALF_OPEN probe."""
        current_state = self.state
        if current_state == CircuitState.OPEN:
            raise CircuitBreakerOpenError(self.name, self.recovery_time_remaining)
        if current_state == CircuitState.HALF_OPEN:
            if self._half_open_probe_in_flight:
                raise CircuitBreakerOpenError(self.name, 0.0)
            # This assignment happens before the caller's first await, making it
            # an atomic single-probe gate within this process's event loop.
            self._half_open_probe_in_flight = True

    def release_probe(self) -> None:
        """Release a half-open probe when the request is cancelled or ignored."""
        self._half_open_probe_in_flight = False

    def record_success(self) -> None:
        """Mark a fully completed execution as successful, resetting counters."""
        if self._state in (CircuitState.HALF_OPEN, CircuitState.OPEN):
            logger.info("Circuit breaker [%s] fully recovered -> CLOSED", self.name)
        self._state = CircuitState.CLOSED
        self._consecutive_failures = 0
        self._half_open_probe_in_flight = False
        self._last_state_change = time.monotonic()

    def record_failure(self, exc: Exception) -> None:
        """Record an external dependency failure."""
        self._consecutive_failures += 1
        self._half_open_probe_in_flight = False
        now = time.monotonic()

        logger.warning(
            "Circuit breaker [%s] recorded failure %d/%d: %s",
            self.name,
            self._consecutive_failures,
            self.failure_threshold,
            exc,
        )

        if (
            self._state == CircuitState.HALF_OPEN
            or self._consecutive_failures >= self.failure_threshold
        ):
            logger.error(
                "Circuit breaker [%s] tripped OPEN! (failures: %d)",
                self.name,
                self._consecutive_failures,
            )
            self._state = CircuitState.OPEN
            self._last_state_change = now

    async def call(self, func: Callable[..., Awaitable[T]], *args: Any, **kwargs: Any) -> T:
        """Execute the awaitable protected by the circuit breaker."""
        self.acquire_permission()

        try:
            result = await func(*args, **kwargs)
            self.record_success()
            return result
        except Exception as exc:
            if self.should_count_failure(exc):
                self.record_failure(exc)
            else:
                self.release_probe()
            raise
        finally:
            self.release_probe()
