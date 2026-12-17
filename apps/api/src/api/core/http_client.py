"""Shared pooled httpx.AsyncClient for outbound API calls (Tavily, E2B, Piston, etc.)."""

from __future__ import annotations

from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

import httpx

_client: httpx.AsyncClient | None = None


def get_http_client() -> httpx.AsyncClient:
    """Return a shared, connection-pooled httpx.AsyncClient."""
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(
            timeout=15.0,
            limits=httpx.Limits(max_connections=100, max_keepalive_connections=20),
        )
    return _client


async def close_http_client() -> None:
    """Close the shared httpx.AsyncClient during app shutdown."""
    global _client
    if _client is not None and not _client.is_closed:
        await _client.aclose()
    _client = None


@asynccontextmanager
async def pooled_http_client() -> AsyncIterator[httpx.AsyncClient]:
    """Yield the shared client without closing it at the end of a request."""
    yield get_http_client()
