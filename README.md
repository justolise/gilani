# GilaniAI

> AI-powered tutoring and study platform for learners across Kenyan and international education pathways.

GilaniAI provides AI tutoring, notes and document learning, retrieval-augmented generation (RAG), quizzes, study planning, teacher escalation, subscription management and M-Pesa payments. Its curriculum profiles cover CBC, CBE, KCSE, IGCSE, TVET, university and college learning.\n\n## Curriculum coverage\n\n- **Kenya:** CBC, CBE and KCSE, with age- and grade-appropriate explanations.\n- **International:** Cambridge IGCSE and related supported pathways.\n- **Technical and vocational:** TVET, competency-based practical learning and trade safety.\n- **Tertiary:** university and college certificate, diploma, undergraduate and postgraduate study.\n\nThe selected curriculum, subject and level guide the tutor and curriculum-resource retrieval. Coverage depends on the availability and licensing of verified syllabus and reference materials; the tutor must state when an authoritative source is unavailable rather than inventing syllabus requirements.

---

## Architecture

| Component         | Technology                | Responsibility                      |
| ----------------- | ------------------------- | ----------------------------------- |
| Public website    | Astro                     | Public pages, content and SEO       |
| Web application   | React + Vite + TypeScript | Authenticated study app and PWA     |
| Backend API       | FastAPI + Python          | API, business logic and AI services |
| Background worker | Python + Arq              | Background jobs (Phase 2+)          |
| Database          | PostgreSQL + pgvector     | Persistent data and vector search   |
| Cache and queue   | Redis                     | Caching, rate limits and job queues |
| Object storage    | S3-compatible abstraction | Provider-independent file storage   |

The four application units (`apps/site`, `apps/web`, `apps/api`, worker) are **independently deployable**.

The legacy application lives in `src/` and remains operational during the incremental migration.

---

## Monorepo layout

```text
gilaniai/
├── apps/
│   ├── site/           # Astro public website
│   ├── web/            # React + Vite + TypeScript study app
│   └── api/            # FastAPI backend
├── packages/
│   ├── ui/             # Shared UI primitives (Phase 1 minimal)
│   └── config/         # Shared TypeScript/ESLint config
├── docs/               # Architecture docs, ADRs, runbooks
├── supabase/           # Historical Supabase migrations (retained)
├── android/            # Capacitor Android project
├── src/                # Legacy application (retained during migration)
├── docker-compose.yml  # Local infrastructure
├── pnpm-workspace.yaml
├── turbo.json
├── MIGRATION.md
└── CONTRIBUTING.md
```

---

## Prerequisites

| Tool    | Version | Install                                                                      |
| ------- | ------- | ---------------------------------------------------------------------------- |
| Node.js | 24.x    | [fnm](https://github.com/Schniz/fnm) or [nvm](https://github.com/nvm-sh/nvm) |
| pnpm    | 12.21.0 | `npm i -g pnpm@12.21.0`                                                      |
| Python  | 3.12.x  | [pyenv](https://github.com/pyenv/pyenv)                                      |
| uv      | 0.13.x  | `pip install uv==0.13.4`                                                     |
| Docker  | 24+     | [Docker Desktop](https://docs.docker.com/get-docker/)                        |

---

## Setup

### 1. JavaScript workspace

```sh
# Install all workspace dependencies
pnpm install

# Confirm pnpm version
pnpm --version  # should print 12.21.0
```

### 2. Python API

```sh
cd apps/api

# Copy the environment example
cp .env.example .env
# Edit .env with your local infrastructure credentials

# Install Python dependencies (locked)
uv sync --locked
```

### 3. Local infrastructure

```sh
# Copy the Docker Compose environment example
cp .env.local.example .env

# Start PostgreSQL, Redis and MinIO
docker compose up -d

# Verify services are healthy
docker compose ps
```

> **Port assignments (local only)**
>
> - PostgreSQL: `127.0.0.1:5433`
> - Redis: `127.0.0.1:6380`
> - MinIO API: `127.0.0.1:9000`
> - MinIO Console: `127.0.0.1:9001`

---

## Development

### Run all applications (legacy app + new apps)

```sh
pnpm dev
```

This runs the legacy app (`src/`) via Vite dev server and the new apps (`apps/site`, `apps/web`) in parallel using Turborepo.

### Run applications individually

```sh
# Legacy application (TanStack Start)
pnpm dev:legacy

# Astro public site only
pnpm --filter site dev

# React/Vite web app only
pnpm --filter web dev

# FastAPI backend
cd apps/api
uv run uvicorn api.main:app --reload --host 127.0.0.1 --port 8000
```

---

## Building

### Production build (new apps only — safe for local use)

```sh
pnpm build
```

Builds `apps/site` and `apps/web` via Turborepo. The legacy app is **excluded** from this command.

### Legacy application build

> ⚠️ **Memory warning:** The legacy production build requires up to 6 GB of RAM. Run only when explicitly needed.

```sh
pnpm build:legacy
```

---

## Testing

### JavaScript tests

```sh
pnpm test
```

### Python API tests

```sh
cd apps/api
uv run pytest src/tests -q
```

### Type checking

```sh
# Root legacy app
pnpm typecheck

# Vite web app
pnpm --filter web exec tsc --noEmit
```

### Linting

```sh
# Root (legacy app)
pnpm lint

# Web app
pnpm --filter web run lint

# Python API
cd apps/api
uv run ruff check src
```

---

## API health and readiness

Once the FastAPI backend is running (`127.0.0.1:8000`):

| Endpoint                      | Purpose                         | Expected response    |
| ----------------------------- | ------------------------------- | -------------------- |
| `GET /api/v1/health`          | Liveness — API process is alive | `{"status": "ok"}`   |
| `GET /api/v1/health/database` | Readiness — database connection | `{"database": "ok"}` |
| `GET /api/v1/health/redis`    | Readiness — Redis connection    | `{"redis": "ok"}`    |
| `GET /docs`                   | Swagger UI (dev only)           | Interactive API docs |
| `GET /redoc`                  | ReDoc (dev only)                | API reference        |

---

## Environment configuration

Environment variable names and their purposes are documented in:

- `apps/api/.env.example` — FastAPI backend settings
- `.env.example` — Legacy application settings
- `.env.local.example` — Local Docker Compose infrastructure

**Never commit `.env` files or real credentials.**

---

## Documentation

| Document                                                                                                       | Purpose                                        |
| -------------------------------------------------------------------------------------------------------------- | ---------------------------------------------- |
| [MIGRATION.md](MIGRATION.md)                                                                                   | Migration tracker — area, status, verification |
| [CONTRIBUTING.md](CONTRIBUTING.md)                                                                             | Branch strategy, workflow, code conventions    |
| [docs/PHASE-1-DECISIONS-README.md](docs/PHASE-1-DECISIONS-README.md)                                           | Phase 1 architecture decisions entry point     |
| [docs/12-phase-1-architecture-baseline.md](docs/12-phase-1-architecture-baseline.md)                           | Approved architecture baseline                 |
| [docs/13-implementation-phase-1-monorepo-foundation.md](docs/13-implementation-phase-1-monorepo-foundation.md) | Phase 1 implementation plan and status         |
| [docs/06-migration-plan.md](docs/06-migration-plan.md)                                                         | Full migration phase plan                      |
| [docs/PRODUCTION-READINESS.md](docs/PRODUCTION-READINESS.md)                                                 | Remaining staging and production acceptance gates |

---

## Migration status

The existing application in `src/` is the production baseline. Migration happens incrementally. See [MIGRATION.md](MIGRATION.md) for the current tracker.

**Phase 1 (current):** Monorepo foundation — workspace, app scaffolds, local infrastructure, CI.
**Phase 2 (next):** Database and identity foundation.
