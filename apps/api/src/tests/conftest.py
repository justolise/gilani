"""Pytest session bootstrap — provides synthetic test-only env vars when .env is absent in CI."""

import os

import pytest

os.environ.setdefault("APP_NAME", "Gilani API Test")
os.environ.setdefault("APP_VERSION", "0.1.0")
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5433/test")
os.environ.setdefault(
    "DATABASE_MIGRATION_URL", "postgresql+psycopg://test:test@localhost:5433/test"
)
os.environ.setdefault("REDIS_URL", "redis://:test@localhost:6380/0")
# LLM — not required for unit tests (mocked); kept empty so Settings parses
os.environ.setdefault("LLM_PROVIDER", "gemini")
os.environ.setdefault("GEMINI_API_KEY", "test-placeholder")
os.environ.setdefault("GEMINI_MODEL", "gemini-2.5-flash")
os.environ.setdefault("STORAGE_PROVIDER", "supabase")
os.environ.setdefault("SUPABASE_URL", "https://example.supabase.co")
os.environ.setdefault("SUPABASE_SERVICE_KEY", "test-service-key")
os.environ.setdefault("S3_BUCKET", "test-bucket")
os.environ.setdefault("EMBEDDING_MODEL", "gemini-embedding-001")
os.environ.setdefault("EMBEDDING_API_KEY", "test-embedding-key")



@pytest.fixture(autouse=True)
def _reset_fastapi_dependency_overrides():
    """Keep global FastAPI dependency overrides isolated between tests."""
    from api.main import app

    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()
