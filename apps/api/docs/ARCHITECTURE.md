# GilaniAI API — Architecture & System Design

**Version:** 1.0.0
**Scope:** `apps/api` (FastAPI Microservice Backend)

---

## 1. Architectural Philosophy

The GilaniAI backend follows Clean Architecture and Domain-Driven Design (DDD):

- **Transport Independence**: Routers only handle HTTP deserialization, validation, status codes, and SSE framing.
- **Service Layer Encapsulation**: Domain rules live strictly in [`api.services`](file:///home/elly/projects/gilani/apps/api/src/api/services), isolated from web frameworks.
- **Data Access Layer**: Repositories in [`api.db.repositories`](file:///home/elly/projects/gilani/apps/api/src/api/db/repositories) wrap SQLAlchemy async queries with strict type guarantees.
- **Provider Portability**: LLMs, storage engines, and SMS providers adhere to abstract Protocol interfaces.

---

## 2. Directory Structure & Layer Responsibilities

```
apps/api/src/api/
├── main.py                   # App initialization, lifespan events, middleware
├── api/
│   ├── router.py             # Top-level API router registering all domain endpoints
│   └── v1/                   # Version 1 route handlers
│       ├── admin.py          # Administrative controls, user metrics, role management
│       ├── auth.py           # Passwordless OTP, session, profile completion
│       ├── chat.py           # SSE streaming, Vercel AI SDK compatibility, grounding
│       ├── communications.py # Contact form, newsletter subscription
│       ├── health.py         # Probes (liveness, readiness, dependencies)
│       ├── me.py             # Current user profile and settings
│       ├── notes.py          # Study note uploads, file validation, RAG triggers
│       ├── notifications.py  # In-app feed, web push, digests, targeted emails
│       ├── payments.py       # M-Pesa STK push, Daraja callbacks, history
│       ├── quizzes.py        # Assessment generation and authoritative grading
│       ├── rate_limits.py    # Daily consumption tracking
│       ├── search.py         # Universal scoped search across threads, notes, quizzes
│       ├── settings.py       # GDPR export, account deletion, preferences
│       ├── study_plans.py    # 7-day revision schedule generation and item toggles
│       ├── teacher_escalations.py # Student question escalation and teacher resolution
│       └── threads.py        # Conversation threads and message history
├── core/
│   ├── config.py             # Strongly typed pydantic-settings configuration
│   ├── errors.py             # AppError taxonomy, exception handlers, error envelopes
│   ├── circuit_breaker.py    # Closed/Open/Half-Open circuit breaker pattern
│   ├── bulkhead.py           # Concurrency-limiting bulkheads
│   ├── timeouts.py           # Request and database statement timeout policies
│   ├── retry.py              # Exponential backoff with decorrelated jitter
│   ├── logging.py            # Structured JSON logging
│   └── dependencies.py       # DB sessions, Redis clients, principal resolution
├── auth/
│   ├── client.py             # Auth client interactions
│   ├── dependencies.py       # Reusable FastAPI auth dependencies
│   ├── guards.py             # RoleGuard, JWTGuard, verify_cron_secret
│   ├── provisioning.py       # User profile creation and sync
│   └── token_verifier.py     # Asymmetric & HMAC JWT verifier
├── db/
│   ├── session.py            # Async engine, connection pooling, session maker
│   ├── models/               # SQLAlchemy 2.0 mapped models (8 schemas)
│   └── repositories/         # Specialized query repositories
├── services/                 # Pure business logic services (15 specialized services)
├── ai/                       # LLM Gateway, providers, grounding tools, title generation
├── storage/                  # Object storage abstractions (S3, MinIO, Supabase)
├── jobs/                     # Arq background workers (document ingest, outbox)
└── schemas/                  # Pydantic request/response data contracts
```

---

## 3. Request Lifecycle

```
Client Request
      │
      ▼
1. Starlette / FastAPI Middleware (CORS, RequestId, Logging)
      │
      ▼
2. Dependency Injection:
   - Extract Bearer JWT from Authorization header
   - TokenVerifier: validate signature & claims -> AuthenticatedPrincipal
   - RoleGuard: verify required roles ('student', 'teacher', 'admin')
   - get_db: acquire async session from connection pool
   - set session variable 'app.current_user_id' for RLS
      │
      ▼
3. Route Handler (v1/*):
   - Validate request payload against Pydantic schema
   - Delegate business operation to domain Service
      │
      ▼
4. Domain Service:
   - Check RateLimiter quotas (Redis)
   - Invoke AI Gateway / Storage Adapter / Repository
   - Enqueue Outbox Events for transactional emails/SMS
      │
      ▼
5. Repository:
   - Execute parameterized async SQLAlchemy query
   - RLS policies filter rows at DB level
      │
      ▼
6. Response Formatting:
   - Serialize response schema / stream SSE chunks
   - Auto-commit or rollback DB transaction
   - Return clean JSON or text/event-stream
```

---

## 4. Key Subsystems

### 4.1 AI Streaming & Tool Grounding Pipeline

The tutoring engine handles real-time learning assistance. Before token emission begins, the pipeline runs:

1. **Safety & Guardrails**: Rejects off-topic, toxic, or non-educational prompts.
2. **Context Enrichment**: Vector search over uploaded student notes (`pgvector`).
3. **External Tools**: Grounding web searches and curriculum syllabus alignment.
4. **Resilient Streaming**: Pushes tokens via Server-Sent Events. In the event of a primary provider failure (e.g. rate limit), the fallback provider chain takes over transparently.

### 4.2 Transactional Outbox Pattern

To prevent distributed transaction failures between PostgreSQL and external email/SMS providers, the backend employs the **Transactional Outbox Pattern**:

1. When an event occurs (e.g., student completes sign-up, payment clears, teacher resolves escalation), an event row is written to `commerce.outbox_events` inside the _same atomic database transaction_.
2. A background worker ([`outbox_worker.py`](file:///home/elly/projects/gilani/apps/api/src/api/jobs/tasks/outbox_worker.py)) polls for pending events, executes external delivery (Resend email, Africa's Talking SMS, Zapier webhook), and marks the event as processed with exponential retry backoff.
