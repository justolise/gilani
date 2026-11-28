# GilaniAI Testing and Quality Strategy

## 1. Test pyramid

### Unit tests

- JWT claim validation.
- Role transition rules.
- Profile provisioning.
- Plan selection and expiry.
- Rate-limit calculations and EAT midnight reset.
- Phone and payment amount validation.
- Payment state machine.
- Quiz scoring and schema validation.
- Study-plan date/duration rules.
- Note chunking and state transitions.
- RAG metadata filters and prompt safety wrappers.

### Repository/database integration tests

Run against PostgreSQL, not mocked Supabase query chains:

- constraints and foreign keys;
- RLS policies using restricted runtime role;
- app identity context isolation;
- transactions and rollbacks;
- payment concurrency;
- outbox idempotency;
- pgvector query behavior;
- Alembic upgrade and downgrade/baseline validation.

### API contract tests

- OpenAPI schema.
- auth 401/403 behavior.
- response envelopes.
- pagination.
- request validation.
- 429 and Retry-After.
- SSE stream headers/framing/terminal events.
- M-Pesa callback payloads.

### Frontend tests

- auth guards and redirects;
- refresh token retry once;
- chat streaming and stall indicator;
- thread switching;
- LaTeX preprocessing/rendering;
- `mhchem` rendering and KaTeX deduplication;
- Mermaid success/fallback rendering;
- upload progress and failure states;
- mobile layout and PWA update flow.

### End-to-end tests

- registration, verification and onboarding;
- login/logout and Google OAuth callback;
- student chat and thread history;
- quiz generation and attempt;
- notes upload and RAG;
- planner generation and completion;
- teacher escalation and resolution;
- admin role change;
- payment initiation, callback and receipt;
- account deletion;
- Android deep link/auth/API compatibility.

### AI evaluations

Golden set across subjects/curricula:

- correctness and key concepts;
- mathematical final answer;
- working/LaTeX validity;
- balanced chemical equations;
- curriculum appropriateness;
- retrieval relevance and citation grounding where applicable;
- prompt injection resistance;
- refusal/safety behavior;
- no system prompt leakage.

Prompt/pipeline changes require eval results attached to the PR.

## 2. Security test matrix

For each resource type, test:

- unauthenticated request;
- student owner;
- student non-owner;
- teacher permitted scope;
- teacher outside scope;
- admin;
- disabled/deleted user;
- expired/revoked token;
- forged role claim;
- pooled connection reused after another user transaction.

RLS tests must run with the actual restricted runtime role, not a superuser or migration role.

## 3. Concurrency tests

- duplicate M-Pesa callbacks;
- simultaneous payment callback and status poll;
- duplicate note chunk jobs;
- simultaneous retry on one chat turn;
- concurrent role changes;
- multiple API instances incrementing rate limits;
- DB pool exhaustion and recovery;
- Redis outage and recovery.

## 4. Performance tests

Targets from product documentation:

- chat time-to-first-token <1.5 s p50 (measure under defined test model/network);
- public site Lighthouse mobile 95+;
- web initial JS <250 KB gzipped;
- slow 3G usable behavior.

Also measure:

- p95/p99 API latency;
- DB query latency;
- connection pool wait;
- vector retrieval latency;
- queue depth/job age;
- token/cost per request;
- M-Pesa callback processing latency.

## 5. CI pipeline

Every PR:

1. Install pinned Node/pnpm and Python/uv versions.
2. Lint frontend and backend.
3. Type-check TypeScript and Python.
4. Run frontend unit tests.
5. Run backend unit tests.
6. Start PostgreSQL + pgvector + Redis service containers.
7. Run Alembic upgrade from clean DB.
8. Run DB/RLS integration tests.
9. Run API contract tests.
10. Build all apps.
11. Regenerate OpenAPI TypeScript types and fail if stale.
12. Run dependency/security scanning.

Nightly or release:

- Playwright E2E.
- AI golden-set eval.
- k6/Locust load test.
- backup restore drill.
- migration drift check.

The current workflow only runs TypeScript typecheck and ESLint. Expand it incrementally; do not assume current CI covers tests/build.
