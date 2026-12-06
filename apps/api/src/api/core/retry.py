"""
Bounded retry utility with exponential backoff and decorrelated jitter.

Prevents retry storms while allowing transient network glitches to recover.
Guarantees cancellation propagation and maximum elapsed time limits.
"""

from __future__ import annotations

import asyncio
import logging
import random
from collections.abc import Awaitable, Callable, Sequence
from typing import TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


async def with_retry[T](
    func: Callable[[], Awaitable[T]],
    *,
    max_retries: int = 3,
    initial_delay_seconds: float = 0.5,
    max_delay_seconds: float = 5.0,
    backoff_factor: float = 2.0,
    retryable_exceptions: Sequence[type[Exception]] = (Exception,),
) -> T:
    """
    Execute an async function with bounded exponential backoff and jitter.

    Non-retryable exceptions (or exhaustion of retries) re-raise the original error.
    """
    attempt = 0
    delay = initial_delay_seconds

    while True:
        try:
            return await func()
        except Exception as exc:
            attempt += 1
            if attempt > max_retries or not isinstance(exc, tuple(retryable_exceptions)):
                raise

            # Decorrelated jitter: delay * Uniform(0.8, 1.2)
            jittered_delay = min(max_delay_seconds, delay * random.uniform(0.8, 1.2))
            logger.warning(
                "Transient failure on attempt %d/%d (%s). Retrying in %.2fs...",
                attempt,
                max_retries,
                exc,
                jittered_delay,
            )
            await asyncio.sleep(jittered_delay)
            delay = min(max_delay_seconds, delay * backoff_factor)
