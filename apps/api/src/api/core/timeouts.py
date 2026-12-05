"""
Timeout utilities for GilaniAI Beta.

Provides explicit, bounded async timeout wrappers for external dependencies,
ensuring no operation waits indefinitely and cancellations propagate cleanly.
"""

from __future__ import annotations

import asyncio
import builtins
from collections.abc import Awaitable
from typing import TypeVar

from api.core.errors import AppError

T = TypeVar("T")


class TimeoutError(AppError):
    """Raised when an operation exceeds its configured deadline."""

    def __init__(self, dependency_name: str, timeout_seconds: float) -> None:
        super().__init__(
            code="OPERATION_TIMEOUT",
            message=f"{dependency_name} operation timed out after {timeout_seconds}s.",
            status_code=504,
        )


async def with_timeout[T](
    coro: Awaitable[T],
    timeout_seconds: float,
    *,
    dependency_name: str = "Dependency",
) -> T:
    """
    Execute an awaitable with a strict deadline.

    Raises TimeoutError if deadline is exceeded, safely canceling the inner task.
    """
    if timeout_seconds <= 0:
        return await coro

    try:
        return await asyncio.wait_for(coro, timeout=timeout_seconds)
    except builtins.TimeoutError as exc:
        raise TimeoutError(dependency_name, timeout_seconds) from exc
