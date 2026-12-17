"""
In-process ASGI concurrency and latency benchmark for GilaniAI FastAPI.

Measures p50, p95, p99, max latency, error rate, and throughput (req/s) across
representative endpoints without requiring external network services.

Usage:
    cd apps/api && .venv/bin/python scripts/load_benchmark.py
"""

from __future__ import annotations

import asyncio
import statistics
import time
import uuid
from unittest.mock import AsyncMock, MagicMock

from httpx import ASGITransport, AsyncClient

from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db, get_redis
from api.main import app


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, int((pct / 100.0) * len(sorted_vals) - 1)))
    return sorted_vals[idx]


async def _bench_endpoint(
    client: AsyncClient,
    method: str,
    path: str,
    *,
    total_requests: int = 200,
    concurrency: int = 25,
) -> dict[str, float | int | str]:
    sem = asyncio.Semaphore(concurrency)
    latencies_ms: list[float] = []
    errors = 0

    async def _one() -> None:
        nonlocal errors
        async with sem:
            t0 = time.perf_counter()
            resp = await client.request(method, path)
            dt = (time.perf_counter() - t0) * 1000.0
            latencies_ms.append(dt)
            if resp.status_code >= 500:
                errors += 1

    wall_start = time.perf_counter()
    await asyncio.gather(*[_one() for _ in range(total_requests)])
    wall_s = time.perf_counter() - wall_start

    latencies_ms.sort()
    return {
        "endpoint": f"{method} {path}",
        "requests": total_requests,
        "concurrency": concurrency,
        "errors": errors,
        "rps": round(total_requests / wall_s, 1),
        "p50_ms": round(statistics.median(latencies_ms), 2),
        "p95_ms": round(_percentile(latencies_ms, 95), 2),
        "p99_ms": round(_percentile(latencies_ms, 99), 2),
        "max_ms": round(max(latencies_ms), 2),
    }


async def main() -> None:
    principal = AuthenticatedPrincipal(
        user_id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
        email="bench@gilaniai.site",
        roles=("student",),
        status="active",
    )

    async def _stub_db():
        db = AsyncMock()
        db.execute = AsyncMock(
            return_value=MagicMock(
                scalar_one_or_none=MagicMock(return_value=None),
                scalars=MagicMock(return_value=MagicMock(all=MagicMock(return_value=[]))),
            )
        )
        yield db

    mock_redis = MagicMock()
    mock_redis.ping = AsyncMock(return_value=True)
    mock_redis.get = AsyncMock(return_value="1")

    app.dependency_overrides[get_current_principal] = lambda: principal
    app.dependency_overrides[get_db] = _stub_db
    app.dependency_overrides[get_redis] = lambda: mock_redis

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://bench") as client:
            results = [
                await _bench_endpoint(
                    client, "GET", "/healthz", total_requests=300, concurrency=30
                ),
                await _bench_endpoint(client, "GET", "/readyz", total_requests=200, concurrency=25),
                await _bench_endpoint(
                    client, "GET", "/v1/payments/plans", total_requests=200, concurrency=25
                ),
                await _bench_endpoint(
                    client, "GET", "/v1/quizzes/options", total_requests=200, concurrency=25
                ),
            ]
        for row in results:
            print(row)
    finally:
        app.dependency_overrides.clear()


if __name__ == "__main__":
    asyncio.run(main())
