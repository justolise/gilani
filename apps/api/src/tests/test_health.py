"""
Phase 1 smoke tests for the GilaniAI API.

Verifies that the FastAPI application can be imported and that
the health endpoint is reachable in-process (no live DB/Redis required).
"""

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(monkeypatch):
    """
    Provide a test client that skips the lifespan (DB + Redis startup).
    We mock the settings to avoid requiring live services for unit tests.
    """
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5433/test")
    monkeypatch.setenv("DATABASE_MIGRATION_URL", "postgresql://test:test@localhost:5433/test")
    monkeypatch.setenv("REDIS_URL", "redis://:test@localhost:6380/0")

    # Import after monkeypatching env so pydantic-settings picks up the values
    from fastapi import FastAPI

    from api.api.v1.health import router

    test_app = FastAPI()
    test_app.include_router(router, prefix="/api/v1")

    return TestClient(test_app)


def test_health_check(client):
    """Health endpoint returns HTTP 200 with status ok."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
