# GilaniAI Quality Assurance & Testing Strategy (QA_STRATEGY.md)

**Classification:** Engineering Standard
**Document Owner:** Senior QA Architect & Test Automation Lead
**Scope:** Full Platform (`apps/api`, `apps/web`, `apps/site`, `packages/*`, and e2e integration)
**Standard:** 100% Deterministic Testing, Automated Test Pyramid, Zero Warnings CI

---

## 1. Test Automation Pyramid

The quality assurance framework follows the classical automated testing pyramid:

```
                  /\
                 /  \     End-to-End Tests (Playwright)
                / E2E\    Full browser workflows (Auth -> Chat -> Quiz -> Pay)
               /------\
              /  API   \   API Integration & Contract Tests (httpx / pytest)
             / Contracts\  OpenAPI schemas, 401/403 RBAC, SSE streaming, Rate Limits
            /------------\
           /   Database   \ Database Integration Tests (PostgreSQL + pgvector)
          /  RLS & Models  \ Alembic migrations, RLS policies, vector similarity queries
         /------------------\
        /    Unit Testing    \ Unit Tests (pytest / vitest)
       /  Pure Domain Logic   \ Auth verifiers, math pre-processors, scoring, phone regex
      /------------------------\
```

---

## 2. Test Suites & Execution Scope

### 2.1 Backend Automated Suite (`apps/api/src/tests/`)

Powered by `pytest`, `pytest-asyncio`, and `httpx.AsyncClient` targeting the FastAPI application:

- **`test_auth_api.py`**: Passwordless OTP requests, verification, session refresh, onboarding.
- **`test_rbac_guards.py`**: Role-based access control, `@has_roles`, principal injection, forbidden bypass attempts.
- **`test_phase4.py`**: Conversation CRUD, message history, Vercel AI SDK SSE streaming, model whitelist enforcement.
- **`test_phase5.py`**: Notes upload, file size limits (10MB), MIME detection, vector embeddings, RAG search.
- **`test_phase6.py`**: Quizzes domain, automated scoring, 7-day study planner generation, teacher escalation resolution.
- **`test_phase7.py`**: M-Pesa STK push validation, Daraja webhook callback idempotency, EAT Redis rate limiting.
- **`test_phase8.py`**: Admin user list/demotion, communications contact/newsletter, transactional outbox dispatch, scoped universal search.
- **`test_settings.py`**: GDPR export, account deletion OTP verification, cookie consent, language preferences.
- **`test_thread_header.py`**: Automated thread title generation and streaming header synthesis.
- **`test_parity_services.py`**: Africa's Talking SMS normalization, HMAC Zapier webhook signing, stuck payment queries.
- **`test_resilience.py`**: Circuit breakers, bulkheads, exponential retry backoff with decorrelated jitter.
- **`integration/test_rls_isolation.py`**: Live PostgreSQL test verifying cross-tenant isolation under `app.current_user_id`.

### 2.2 Frontend & Server Function Suite (`vitest`)

Powered by `vitest` targeting React components, Markdown parsers, and TypeScript utilities:

- **`src/server/rate-limit.server.test.ts`**: Rate limit constants, circuit breaker thresholds, Kenyan phone/amount regex validators (24 tests).
- **`src/server/ai-gateway.server.test.ts`**: Token budget message truncation, prompt guard safety, retryable error classifications (14 tests).
- **`src/routes/api/-chat.test.ts`**: SSE streaming anti-buffering headers for Vercel/Nginx proxy compatibility.
- **`src/client/components/tutor/markdown/MarkdownLists.test.tsx`**: Rendering hierarchical lists, KaTeX math integration, and chemistry notation.

---

## 3. Strict Quality Gates & Enforcement

Every pull request and build must pass the following quality gates in CI before merging:

1. **Linting (`ruff`)**: 0 errors, 0 warnings across all Python sources.
2. **Formatting (`ruff format`)**: 100% adherence to repository format rules.
3. **Type Analysis (`pyright`)**: 0 errors, 0 warnings under Python 3.12 strict resolution.
4. **Unit/API Tests (`pytest`)**: 100% pass rate, **0 unhandled warnings or deprecations**.
5. **Frontend Lint & Typecheck**: `pnpm --filter web exec tsc --noEmit` and `pnpm --filter web run lint` with 0 errors.
6. **Frontend Builds**: `pnpm --filter site run build` and `pnpm --filter web run build` complete without errors.

---

## 4. Test Environments & Isolation Standards

1. **No External Network Dependency**: Unit and contract tests must run deterministically offline using mocks or local services.
2. **Local PostgreSQL & Redis Containers**: Integration tests utilize containerized services launched via `docker-compose.yml` (`pgvector` on 5433, `redis` on 6380).
3. **No Superuser Bypasses**: Database tests must run as the runtime role (`gilani_runtime`), never as `postgres` or `superuser`, ensuring RLS policies cannot be bypassed.
4. **Synthetic Test Data**: Zero production secrets or real student personal identifiable information (PII) are permitted in test fixtures.
