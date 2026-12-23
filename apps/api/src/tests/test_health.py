"""
Phase 1 & Phase 2 health, readiness, and error-envelope tests.
"""

from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.api.v1.health import router
from api.core.dependencies import get_db, get_redis
from api.core.errors import NotFoundError, RequestIDMiddleware, register_exception_handlers


@pytest.fixture()
def app_with_mocks():
    test_app = FastAPI()
    test_app.add_middleware(RequestIDMiddleware)
    register_exception_handlers(test_app)
    test_app.include_router(router)
    test_app.include_router(router, prefix="/api/v1", include_in_schema=False)

    @test_app.get("/missing")
    async def missing_route():
        raise NotFoundError()

    return test_app


def test_liveness_endpoints(app_with_mocks):
    client = TestClient(app_with_mocks)
    for path in ("/healthz", "/api/v1/health", "/api/v1/health/live"):
        response = client.get(path)
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
        assert "X-Request-ID" in response.headers


def test_health_openapi_has_unique_operation_ids(app_with_mocks):
    operations = [
        operation
        for path in app_with_mocks.openapi()["paths"].values()
        for operation in path.values()
        if isinstance(operation, dict) and "operationId" in operation
    ]
    operation_ids = [operation["operationId"] for operation in operations]
    assert len(operation_ids) == len(set(operation_ids))


def test_readiness_ready(app_with_mocks):
    mock_db = AsyncMock()
    mock_redis = AsyncMock()
    mock_redis.ping.return_value = True

    app_with_mocks.dependency_overrides[get_db] = lambda: mock_db
    app_with_mocks.dependency_overrides[get_redis] = lambda: mock_redis

    client = TestClient(app_with_mocks)
    response = client.get("/readyz")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "checks": {"database": "ok", "redis": "ok"},
    }


def test_readiness_degraded_hides_internals(app_with_mocks):
    mock_db = AsyncMock()
    mock_db.execute.side_effect = RuntimeError("postgresql://secret:pass@db:5432/prod")
    mock_redis = AsyncMock()
    mock_redis.ping.return_value = True

    app_with_mocks.dependency_overrides[get_db] = lambda: mock_db
    app_with_mocks.dependency_overrides[get_redis] = lambda: mock_redis

    client = TestClient(app_with_mocks)
    response = client.get("/readyz")
    assert response.status_code == 503
    body = response.json()
    assert body == {
        "status": "degraded",
        "checks": {"database": "unavailable", "redis": "ok"},
    }
    assert "secret" not in response.text


def test_readiness_redis_missing_is_degraded(app_with_mocks):
    mock_db = AsyncMock()
    app_with_mocks.dependency_overrides[get_db] = lambda: mock_db
    app_with_mocks.dependency_overrides[get_redis] = lambda: None

    client = TestClient(app_with_mocks)
    response = client.get("/readyz")
    assert response.status_code == 503
    assert response.json() == {
        "status": "degraded",
        "checks": {"database": "ok", "redis": "unavailable"},
    }


def test_standard_error_envelope(app_with_mocks):
    client = TestClient(app_with_mocks)
    response = client.get("/missing", headers={"X-Request-ID": "req-123"})
    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "RESOURCE_NOT_FOUND",
            "message": "The requested resource was not found.",
            "request_id": "req-123",
        }
    }
