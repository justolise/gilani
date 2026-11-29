"""Pytest session bootstrap — provides synthetic test-only env vars when .env is absent in CI."""

import os

os.environ.setdefault("APP_NAME", "Gilani API Test")
os.environ.setdefault("APP_VERSION", "0.1.0")
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5433/test")
os.environ.setdefault(
    "DATABASE_MIGRATION_URL", "postgresql+psycopg://test:test@localhost:5433/test"
)
os.environ.setdefault("REDIS_URL", "redis://:test@localhost:6380/0")
