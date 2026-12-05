"""
Bulkhead resource isolation for GilaniAI Beta.

Prevents a heavy or failing feature (e.g. concurrent chat generation or
document chunking) from consuming all available application threads,
sockets, or database connections.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from api.core.config import settings
from api.core.errors import AppError


class BulkheadLimitExceededError(AppError):
    """Raised when a feature's concurrency limit has been reached."""

    def __init__(self, feature_name: str, max_concurrent: int) -> None:
        super().__init__(
            code="TOO_MANY_REQUESTS",
            message=f"{feature_name} concurrency limit ({max_concurrent}) exceeded. Please try again shortly.",  # noqa: E501
            status_code=429,
        )


class Bulkhead:
    """
    Semaphore-based concurrency bulkhead.

    Guarantees that a feature cannot exceed its assigned execution budget.
    """

    def __init__(self, name: str, max_concurrent: int) -> None:
        self.name = name
        self.max_concurrent = max_concurrent
        self._semaphore = asyncio.Semaphore(max_concurrent)

    @asynccontextmanager
    async def acquire(self) -> AsyncGenerator[None, None]:
        # Fast non-blocking check
        if self._semaphore.locked() and self._semaphore._value == 0:
            raise BulkheadLimitExceededError(self.name, self.max_concurrent)

        try:
            # Short acquire timeout so we don't queue unbounded waiting requests
            await asyncio.wait_for(self._semaphore.acquire(), timeout=0.1)
        except TimeoutError as exc:
            raise BulkheadLimitExceededError(self.name, self.max_concurrent) from exc

        try:
            yield
        finally:
            self._semaphore.release()


# Feature-specific bulkheads:
chat_bulkhead = Bulkhead("Chat Generation", max_concurrent=settings.ai_max_concurrent_chats)
notes_bulkhead = Bulkhead("Notes Processing", max_concurrent=20)
