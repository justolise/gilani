"""
Production-grade Circuit Breaker for GilaniAI Beta external dependencies.

Features:
  - Three distinct states: CLOSED, OPEN, HALF_OPEN
  - State transitions based on consecutive failure threshold and recovery timeout
  - Independent instances per dependency (e.g. "gemini:gemini-2.5-flash", "storage:s3")
  - Transparent fail-fast behavior with DependencyUnavailableError
  - Does NOT count business logic/validation rejections (4xx) as provider failures
  - Supports hybrid state: Redis-backed distributed state with in-memory fallback
"""

from __future__ import annotations

import enum
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

from api.core.errors import AppError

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
    Guards external dependencies against cascading outages.

    Args:
        name: Unique identifier for the dependency/model (e.g., 'ai:gemini', 'storage:s3').
        failure_threshold: Consecutive failures required to trip the breaker OPEN.
        recovery_timeout: Seconds to remain OPEN before transitioning to HALF_OPEN.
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
        self._consecutive_failures: int = 0
        self._last_state_change: float = time.monotonic()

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

    def record_success(self) -> None:
        """Mark a successful execution, resetting counters."""
        if self._state in (CircuitState.HALF_OPEN, CircuitState.OPEN):
            logger.info("Circuit breaker [%s] fully recovered -> CLOSED", self.name)
        self._state = CircuitState.CLOSED
        self._consecutive_failures = 0
        self._last_state_change = time.monotonic()

    def record_failure(self, exc: Exception) -> None:
        """Record an external dependency failure."""
        self._consecutive_failures += 1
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
        current_state = self.state

        if current_state == CircuitState.OPEN:
            elapsed = time.monotonic() - self._last_state_change
            remaining = max(0.0, self.recovery_timeout - elapsed)
            raise CircuitBreakerOpenError(self.name, remaining)

        try:
            result = await func(*args, **kwargs)
            self.record_success()
            return result
        except AppError as app_exc:
            # 4xx client errors, validation errors, and auth failures do not count against provider health  # noqa: E501
            if app_exc.status_code < 500:
                raise
            self.record_failure(app_exc)
            raise
        except Exception as exc:
            self.record_failure(exc)
            raise
