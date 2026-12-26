# GilaniAI API — FastAPI Production Backend

[![CI](https://github.com/justolise/gilani/actions/workflows/ci.yml/badge.svg)](https://github.com/justolise/gilani/actions/workflows/ci.yml)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/downloads/release/python-3120/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.165+-009688.svg)](https://fastapi.tiangolo.com)
[![License: Proprietary](https://img.shields.io/badge/License-Proprietary-red.svg)](#)

> **Production API Service:** Comprehensive high-performance, asynchronous backend powering GilaniAI — Kenya's localized AI tutoring and exam revision platform for CBC and 8-4-4 curriculums (KCPE, KCSE, JSS, KPSEA).

---

## Table of Contents

1. [Architecture Overview](#architecture-overview)
2. [Prerequisites & Development Setup](#prerequisites--development-setup)
3. [Environment Configuration](#environment-configuration)
4. [API Endpoints Reference](#api-endpoints-reference)
5. [Database Architecture & 8-Schema Partitioning](#database-architecture--8-schema-partitioning)
6. [Security Implementation & Compliance](#security-implementation--compliance)
7. [AI Gateway, Pre-Streaming & Grounding](#ai-gateway-pre-streaming--grounding)
8. [Background Workers & Job Processing](#background-workers--job-processing)
9. [Testing, Linting & Quality Verification](#testing-linting--quality-verification)
10. [Detailed Subsystem Documentation](#detailed-subsystem-documentation)

---

## Architecture Overview

The GilaniAI backend is designed under strict domain-driven, provider-independent, and cloud-portable architecture patterns. It cleanly isolates business logic from third-party cloud providers (Supabase, AWS, Safaricom Daraja, Google Gemini).

```
                                  ┌────────────────────────┐
                                  │   Client Applications  │
                                  │  (Web, PWA, Android)   │
                                  └───────────┬────────────┘
                                              │ HTTPS / WSS
                                              ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                                FastAPI Gateway (`apps/api`)                             │
│                                                                                        │
│  ┌───────────────────────┐  ┌────────────────────────┐  ┌───────────────────────────┐  │
│  │   Auth & RBAC Layer   │  │   Resilience & Limits  │  │   Standardized Responses  │  │
│  │  - JWT Verification   │  │  - EAT Sliding Window  │  │  - Consistent Errors      │  │
│  │  - User Provisioning  │  │  - Circuit Breakers    │  │  - Audit Log Middleware   │  │
│  │  - Tenant Isolation   │  │  - Bulkheads & Timeouts│  │  - Envelope Formatting    │  │
│  └──────────┬────────────┘  └───────────┬────────────┘  └─────────────┬─────────────┘  │
│             │                           │                             │                │
│             ▼                           ▼                             ▼                │
│  ┌──────────────────────────────────────────────────────────────────────────────────┐  │
│  │                               Domain Service Layer                               │  │
│  │  - IdentityService     - LearningService     - KnowledgeService (RAG)            │  │
│  │  - QuizService         - StudyPlannerService - PaymentService (M-Pesa)           │  │
│  │  - RateLimiterService  - NotificationService - SearchService                     │  │
│  │  - EmailService        - SMSService          - ZapierService                     │  │
│  └──────────────────────────────────────┬───────────────────────────────────────────┘  │
│                                         │                                              │
│             ┌───────────────────────────┼───────────────────────────┐                  │
│             ▼                           ▼                           ▼                  │
│  ┌──────────────────────┐  ┌───────────────────────────┐  ┌─────────────────────────┐  │
│  │ Storage Abstraction  │  │     AI & LLM Gateway      │  │  Repository Layer (SQL) │  │
│  │  - S3 / MinIO        │  │  - Multi-Model Providers  │  │  - SQLAlchemy Async     │  │
│  │  - Supabase Storage  │  │  - Grounding & Pre-stream │  │  - Row-Level Security   │  │
│  │  - Local Mock        │  │  - Resilient Fallback     │  │  - 8 Business Schemas   │  │
│  └──────────────────────┘  └───────────────────────────┘  └───────────┬─────────────┘  │
└───────────────────────────────────────────────────────────────────────┼────────────────┘
                                                                        │
                                   ┌────────────────────────────────────┼────────────────┐
                                   ▼                                    ▼                ▼
                     ┌───────────────────────────┐       ┌────────────────────────┐ ┌─────────┐
                     │ PostgreSQL 16 + pgvector  │       │ Redis (Cache & Limits) │ │ S3/MinIO│
                     │ (8 Portable Namespaces)   │       │ (EAT Window Quotas)    │ │ Storage │
                     └───────────────────────────┘       └────────────────────────┘ └─────────┘
```

---

## Prerequisites & Development Setup

### System Requirements

- **Python**: `3.12.x` (strictly enforced via pyproject.toml)
- **uv**: Fast Python package installer and resolver (`uv>=0.13.4`)
- **Docker & Docker Compose**: For local PostgreSQL + pgvector, Redis, and MinIO storage
- **Tesseract OCR**: Required for scanned PDFs, images, and embedded DOCX images. On Fedora run `sudo dnf install tesseract`; on Debian/Ubuntu run `sudo apt-get install tesseract-ocr`. Install language packs matching `DOCUMENT_OCR_LANGUAGES`.

### Quick Start

1. **Start Local Infrastructure:**

   ```bash
   docker compose up -d
   ```

   _Services launched:_
   - PostgreSQL (pgvector): `localhost:5433`
   - Redis: `localhost:6380`
   - MinIO Object Storage: `localhost:9000` (Console: `localhost:9001`)

2. **Navigate & Configure Environment:**

   ```bash
   cd apps/api
   cp .env.example .env
   ```

3. **Install Dependencies (Locked):**

   ```bash
   uv sync --locked
   ```

4. **Apply Database Migrations:**

   ```bash
   uv run alembic upgrade head
   ```

5. **Run the Development Server:**

   ```bash
   uv run uvicorn api.main:app --reload --host 127.0.0.1 --port 8000
   ```

Scanned-document OCR uses the system Tesseract executable. The API detects when it is missing and returns an actionable extraction error rather than silently dropping scanned content. Configure `DOCUMENT_OCR_LANGUAGES`, `DOCUMENT_OCR_TIMEOUT_SECONDS`, and `DOCUMENT_OCR_DPI` for the runtime environment. PDF pages, DOCX archives, embedded image counts, and extracted text are bounded by the document extraction settings in `api/core/config.py`.

Interactive Swagger documentation is available at `http://127.0.0.1:8000/docs` in development mode.

---

## Environment Configuration

All settings are strongly typed and validated through Pydantic's `BaseSettings` in [`api.core.config.Settings`](file:///home/elly/projects/gilani/apps/api/src/api/core/config.py).

| Variable                | Type   | Default                    | Description                                                          |
| :---------------------- | :----- | :------------------------- | :------------------------------------------------------------------- |
| `DATABASE_URL`          | string | _required_                 | Async PostgreSQL connection string (`postgresql+asyncpg://...`)      |
| `DATABASE_POOL_SIZE`    | int    | `10`                       | SQLAlchemy connection pool size                                      |
| `REDIS_URL`             | string | `redis://localhost:6380/0` | Redis connection URL for rate limiting & cache                       |
| `GEMINI_API_KEY`        | string | `""`                       | Google Gemini API key for tutoring, quizzes, title gen               |
| `GROQ_API_KEY`          | string | `""`                       | Groq high-speed provider API key (fallback chain)                    |
| `ANTHROPIC_API_KEY`     | string | `""`                       | Anthropic Claude API key                                             |
| `OPENAI_API_KEY`        | string | `""`                       | OpenAI API key                                                       |
| `SUPABASE_URL`          | string | `""`                       | Supabase project URL for JWT token verification                      |
| `SUPABASE_JWT_SECRET`   | string | `""`                       | Supabase JWT secret for HS256 token verification                     |
| `MPESA_CONSUMER_KEY`    | string | `""`                       | Safaricom Daraja API Consumer Key                                    |
| `MPESA_CONSUMER_SECRET` | string | `""`                       | Safaricom Daraja API Consumer Secret                                 |
| `MPESA_PASSKEY`         | string | `""`                       | Safaricom Daraja STK Push Passkey                                    |
| `MPESA_SHORTCODE`       | string | `""`                       | Business Paybill / Till Number                                       |
| `CRON_SECRET`           | string | `""`                       | Secret required for cron endpoints (e.g. `/v1/notifications/digest`) |
| `ZAPIER_WEBHOOK_URL`    | string | `""`                       | Outgoing Zapier webhook URL for CRM / automation                     |
| `ZAPIER_WEBHOOK_SECRET` | string | `""`                       | HMAC-SHA256 signature secret for Zapier payload signing              |
| `AT_USERNAME`           | string | `""`                       | Africa's Talking SMS API username                                    |
| `AT_API_KEY`            | string | `""`                       | Africa's Talking SMS API Key                                         |
| `STORAGE_PROVIDER`      | string | `s3`                       | Storage backend (`s3` or `supabase`)                                 |
| `S3_ENDPOINT_URL`       | string | `http://localhost:9000`    | S3 / MinIO endpoint                                                  |
| `S3_BUCKET_NAME`        | string | `gilani-notes`             | Storage bucket for uploaded notes and study materials                |

---

## API Endpoints Reference

All endpoints are versioned under `/v1` prefix.

### 1. Health & Probes

- `GET /v1/health` — Liveness probe (process is running)
- `GET /v1/health/database` — Database connectivity probe
- `GET /v1/health/redis` — Redis connectivity probe
- `GET /healthz` — Kubernetes liveness probe
- `GET /readyz` — Kubernetes readiness probe (checks DB + Redis)
- `GET /health/dependencies` — Detailed status of all external dependencies

### 2. Authentication & Identity

- `POST /v1/auth/request-otp` — Request 6-digit OTP via email or SMS
- `POST /v1/auth/verify-otp` — Verify OTP and receive JWT credentials
- `POST /v1/auth/complete-profile` — Set initial curriculum, grade level, and display name
- `POST /v1/auth/refresh` — Refresh access token
- `POST /v1/auth/logout` — Revoke active session tokens
- `GET /v1/me` — Retrieve authenticated user profile, roles, and settings
- `PATCH /v1/me` — Update display name, grade, curriculum, school

### 3. Tutoring & Chat Streaming

- `GET /v1/threads` — List user's study conversations (paginated)
- `POST /v1/threads` — Create a new study session thread
- `GET /v1/threads/{id}` — Retrieve conversation details with recent messages
- `DELETE /v1/threads/{id}` — Archive or delete a conversation
- `POST /v1/threads/{id}/title` — AI-generate dynamic conversation title
- `POST /v1/chat/{thread_id}/message` — **SSE AI Streaming Engine** with multi-tool grounding, RAG context enrichment, web search injection, and dynamic title merging

### 4. Knowledge Base & RAG Notes

- `POST /v1/notes/upload` — Upload revision materials (PDF, TXT, DOCX, Markdown up to 10MB)
- `GET /v1/notes` — List uploaded notes with processing statuses
- `GET /v1/notes/{id}` — Retrieve specific note details and chunking status
- `DELETE /v1/notes/{id}` — Remove note and purge vector embeddings

### 5. Quizzes & Self-Assessment

- `POST /v1/quizzes/generate` — Generate adaptive 5-10 question quiz based on topic or uploaded notes
- `GET /v1/quizzes/{id}` — Get quiz details and questions
- `POST /v1/quizzes/{id}/submit` — Authoritative server-side grading and scoring
- `GET /v1/quizzes/{id}/attempts` — History of attempts and performance breakdown

### 6. Study Planner

- `POST /v1/study-plans/generate` — Generate 7-day personalized schedule targeting weak subjects
- `GET /v1/study-plans` — Retrieve current active study plans
- `PATCH /v1/study-plans/{plan_id}/items/{item_id}` — Toggle completion status of revision items

### 7. Teacher Escalations

- `POST /v1/threads/{thread_id}/escalate` — Escalate a difficult problem to human teachers
- `GET /v1/teacher/escalations` — _(Teacher/Admin)_ Queue of pending student escalations
- `PATCH /v1/teacher/escalations/{id}` — _(Teacher/Admin)_ Resolve escalation with teacher guidance notes

### 8. Payments & M-Pesa (Daraja)

- `POST /v1/payments/mpesa/stkpush` — Trigger Daraja STK Push prompt to student/parent phone
- `POST /v1/payments/mpesa/callback` — Daraja webhook callback handler (idempotent ledger recording)
- `GET /v1/payments/history` — Student payment transaction history
- `GET /v1/admin/payments/stuck-check` — _(Admin)_ Check pending STK transactions older than threshold

### 9. Rate Limiting & Quotas

- `GET /v1/rate-limits/status` — Current daily allowance and consumed quota across chat, quizzes, notes

### 10. Settings & GDPR/DPA Compliance

- `PATCH /v1/settings` — Update preferences (language, time zone, cookies, analytics consent)
- `POST /v1/settings/clear-chat` — Permanently purge conversation and message history
- `GET /v1/settings/export` — Export all student data in JSON format
- `POST /v1/settings/request-deletion` — Request account deletion OTP verification code
- `POST /v1/settings/confirm-deletion` — Confirm OTP and execute full account and data erasure
- `POST /v1/settings/events` — Consent-aware audit event logging

### 11. Notifications

- `GET /v1/notifications` — In-app notification feed (paginated)
- `PATCH /v1/notifications/{id}/read` — Mark notification as read
- `POST /v1/notifications/read-all` — Mark all notifications as read
- `POST /v1/notifications/push/subscribe` — Register Web Push subscription credentials
- `POST /v1/notifications/push/unsubscribe` — De-register Web Push subscription
- `POST /v1/notifications/digest` — _(Cron)_ Trigger weekly study digest distribution
- `POST /v1/notifications/email` — _(Teacher/Admin)_ Send targeted email to student

### 12. Admin Management

- `GET /v1/admin/users` — Paginated user directory with role and engagement metrics
- `PATCH /v1/admin/users/{id}/role` — Assign or revoke roles (`admin`, `teacher`, `student`) with self-revocation protection
- `GET /v1/admin/stats` — High-level platform statistics

---

## Database Architecture & 8-Schema Partitioning

The database is built on PostgreSQL 16 + `pgvector` partitioned into 8 business schemas with strict Row-Level Security (RLS) enforcement:

```
┌────────────────────────────────────────────────────────────────────────┐
│                        PostgreSQL 16 Database                          │
│                                                                        │
│  1. identity       - users, user_profiles, user_roles, user_settings   │
│  2. learning       - conversations, messages, feedback, escalations    │
│  3. knowledge      - documents, document_chunks (with embeddings)      │
│  4. commerce       - subscriptions, payments, ledger, outbox_events    │
│  5. communications - contact_messages, newsletter_subscribers          │
│  6. analytics      - daily_usage_rollups, rate_limit_counters          │
│  7. audit          - audit_logs (immutable security events)            │
│  8. public         - extensions, migrations, base alembic tables       │
└────────────────────────────────────────────────────────────────────────┘
```

### Row-Level Security (RLS)

The database enforces tenant isolation using session variable `app.current_user_id`:

```sql
ALTER TABLE learning.conversations ENABLE ROW LEVEL SECURITY;

CREATE POLICY conversations_owner_isolation ON learning.conversations
    FOR ALL
    USING (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid);
```

---

## Security Implementation & Compliance

For complete architectural threat models, cryptographic protocols, and security standards, see [`apps/api/docs/SECURITY.md`](file:///home/elly/projects/gilani/apps/api/docs/SECURITY.md).

Key safeguards:

1. **Zero Raw Password Storage**: Authentication is 100% passwordless via SHA-256 hashed 6-digit OTP codes expiring in 10 minutes.
2. **Strict RBAC & Role Enforcement**: Endpoint guards check verified JWT token claims with immutable DB verification.
3. **Admin Self-Revocation Protection**: Admins cannot demote their own account, preventing orphaned administrative states.
4. **Data Protection Act (Kenya DPA 2019 & GDPR)**: Complete right-to-be-forgotten and data export pipelines with cryptographic OTP confirmation.
5. **Circuit Breakers & Bulkheads**: Outgoing AI provider calls and payment webhooks are protected with circuit breakers (Closed $\to$ Open on 5 errors) and concurrency limits.

---

## AI Gateway, Pre-Streaming & Grounding

The AI Engine ([`api.ai`](file:///home/elly/projects/gilani/apps/api/src/api/ai)) handles reasoning, tutoring, and assessment:

1. **Pre-Streaming Grounding Pipeline:**
   Before a single token is streamed to the student, the gateway executes:
   - Moderation and guardrail verification.
   - Vector RAG lookup against the student's revision notes using cosine distance `<->` on 768-dimensional embeddings.
   - Grounding tools (web search, calculator, syllabus verifier).
2. **Provider Failover Chain:**
   Primary: Google Gemini $\to$ Fallback 1: Groq (Llama 3 70B) $\to$ Fallback 2: Anthropic Claude $\to$ Fallback 3: OpenAI GPT-4o.
3. **Streaming Protocol:**
   Emits Vercel AI SDK compatible Server-Sent Events (`0:"text"`, `d:{"finishReason": "stop"}`).

---

## Background Workers & Job Processing

Asynchronous processing is powered by Redis + Arq workers:

- **Document Ingest Worker** ([`document_ingest.py`](file:///home/elly/projects/gilani/apps/api/src/api/jobs/tasks/document_ingest.py)):
  Extracts text from uploaded PDF/Word documents, chunks text (1,000 chars, 200 overlap), calculates 768-dim embeddings, and stores into `knowledge.document_chunks`.
- **Transactional Outbox Worker** ([`outbox_worker.py`](file:///home/elly/projects/gilani/apps/api/src/api/jobs/tasks/outbox_worker.py)):
  Guarantees at-least-once delivery for transactional emails, SMS notifications, and webhook dispatches from `commerce.outbox_events`.

---

## Testing, Linting & Quality Verification

GilaniAI maintains strict 100% clean CI quality gates:

```bash
# 1. Lint checks
uv run ruff check src/ alembic/

# 2. Format checks
uv run ruff format src/ alembic/ --check

# 3. Static type analysis (strict)
uv run pyright src/

# 4. Unit & Integration test suite
uv run pytest -q
```

**Quality Metric:**

- **Ruff:** 0 warnings, 0 errors across 142 files
- **Pyright:** 0 errors, 0 warnings, 0 informations
- **Pytest:** 178 passed, 1 skipped (live PostgreSQL DB check), **0 warnings**

---

## Detailed Subsystem Documentation

- [Security & Threat Mitigation Guide](file:///home/elly/projects/gilani/apps/api/docs/SECURITY.md)
- [API Architecture & Component Boundaries](file:///home/elly/projects/gilani/apps/api/docs/ARCHITECTURE.md)
- [Database Schema & Migration Reference](file:///home/elly/projects/gilani/apps/api/docs/DATABASE.md)
- [Operations & Runbooks Guide](file:///home/elly/projects/gilani/docs/09-operations-runbooks.md)
