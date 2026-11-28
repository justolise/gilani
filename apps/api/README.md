# GilaniAI API — FastAPI Backend

> **Phase 1 status:** Scaffold implemented. Health and readiness endpoints verified.

## Overview

The FastAPI backend is the application business-logic and authorization boundary for GilaniAI.

- **Versioned API prefix:** `/v1`
- **OpenAPI docs:** `GET /docs` (Swagger UI, development only)
- **ReDoc:** `GET /redoc` (development only)

## Prerequisites

- Python 3.12.x
- uv 0.13.x (`pip install uv==0.13.4`)
- Local Docker Compose services running (PostgreSQL and Redis)

## Setup

```sh
cd apps/api

# Copy the environment file
cp .env.example .env
# Fill in the values — see Environment variables below

# Install dependencies (locked)
uv sync --locked
```

## Running

```sh
uv run uvicorn api.main:app --reload --host 127.0.0.1 --port 8000
```

## Health and readiness endpoints

| Endpoint                      | Type      | Purpose                   | Expected response    |
| ----------------------------- | --------- | ------------------------- | -------------------- |
| `GET /api/v1/health`          | Liveness  | API process is alive      | `{"status": "ok"}`   |
| `GET /api/v1/health/database` | Readiness | Database connection check | `{"database": "ok"}` |
| `GET /api/v1/health/redis`    | Readiness | Redis connection check    | `{"redis": "ok"}`    |

**Liveness** (`/health`) does not check external dependencies. Use it as a process health check.

**Readiness** (`/health/database`, `/health/redis`) verifies that required local services are reachable. These will return an error if the Docker Compose stack is not running.

## Code structure

```text
src/
└── api/
    ├── main.py              # FastAPI application factory, lifespan
    ├── api/
    │   └── v1/
    │       └── health.py    # Health and readiness routes
    ├── core/
    │   ├── config.py        # pydantic-settings configuration
    │   └── dependencies.py  # FastAPI dependency providers
    ├── db/
    │   ├── session.py       # SQLAlchemy async engine and session factory
    │   └── models/
    │       └── base.py      # SQLAlchemy declarative base
    ├── auth/                # Authentication (Phase 2+)
    ├── services/            # Domain services (Phase 2+)
    ├── schemas/             # Pydantic request/response schemas (Phase 2+)
    ├── ai/                  # AI gateway (Phase 4+)
    ├── storage/             # S3 storage adapter (Phase 2+)
    ├── payments/            # M-Pesa integration (Phase 7+)
    ├── notifications/       # Notification services (Phase 8+)
    └── jobs/                # Arq background jobs (Phase 5+)
```

## Linting and testing

```sh
# Lint
uv run ruff check src

# Format check
uv run ruff format --check src

# Type check (not yet enforced in CI)
uv run pyright src

# Tests
uv run pytest src/tests -q
```

## Environment variables

| Variable                 | Required | Purpose                                                            |
| ------------------------ | -------- | ------------------------------------------------------------------ |
| `APP_NAME`               | No       | Application name in OpenAPI docs (default: `Gilani API`)           |
| `APP_VERSION`            | No       | Application version in OpenAPI docs (default: `0.1.0`)             |
| `ENVIRONMENT`            | No       | `development`, `staging`, or `production` (default: `development`) |
| `DEBUG`                  | No       | Enable debug mode (default: `false`)                               |
| `DATABASE_URL`           | **Yes**  | Async PostgreSQL URL (`postgresql+asyncpg://...`)                  |
| `DATABASE_MIGRATION_URL` | **Yes**  | Sync PostgreSQL URL for Alembic (`postgresql://...`)               |
| `REDIS_URL`              | **Yes**  | Redis URL (`redis://:password@host:port/db`)                       |

See `.env.example` for the expected format with local Docker Compose defaults.

## Out of scope for Phase 1

- ZITADEL authentication integration
- Production database connections
- Alembic schema migrations
- Business logic endpoints
- Arq background worker
