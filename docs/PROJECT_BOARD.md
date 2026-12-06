# GilaniAI Migration & Project Board

**Repository:** `justolise/gilani`
**Active Working Branch:** `migration/monorepo-foundation`
**Last Updated:** December 2026
**Status Key:**

- 🟢 **DONE / VERIFIED** — Implementation complete, automated unit/integration tests passing in CI, zero warnings.
- 🟡 **IN PROGRESS** — Active implementation or refactoring in flight.
- ⚪ **TODO / PLANNED** — Defined in architecture roadmap, pending start.
- 🔴 **BLOCKED** — Dependent on external live production credential or resource.

---

## Kanban Board Overview

```
┌─────────────────────────────────┬─────────────────────────────────┬─────────────────────────────────┐
│           TODO / BACKLOG        │           IN PROGRESS           │         DONE / VERIFIED         │
├─────────────────────────────────┼─────────────────────────────────┼─────────────────────────────────┤
│ • Production domain cutover     │ • Frontend integration & hook   │ • Monorepo pnpm & Turborepo     │
│ • External load soak tests      │   alignment with new endpoints  │ • FastAPI production backend    │
│ • Daraja live Safaricom certs   │ • Public Astro landing polish   │ • 8-schema PostgreSQL + pgvector│
│ • Production backup automation  │                                 │ • 100% passwordless OTP auth    │
│                                 │                                 │ • Pre-streaming AI & tools      │
│                                 │                                 │ • M-Pesa STK push & webhooks    │
│                                 │                                 │ • Clean test suite (0 warnings) │
└─────────────────────────────────┴─────────────────────────────────┴─────────────────────────────────┘
```

---

## Detailed Sprint Columns

### 🟢 Done / Verified (Completed Milestones)

| Task ID          | Domain / Module                | Details                                                                                   | Verification / Tests                           |
| :--------------- | :----------------------------- | :---------------------------------------------------------------------------------------- | :--------------------------------------------- |
| **MONO-01**      | Workspace & Package Manager    | Migrated to pnpm v12 + Turborepo; `package-lock.json` pruned.                             | Frozen lockfile install verified in CI.        |
| **MONO-02**      | Local Infrastructure           | Docker Compose with pgvector (5433), Redis (6380), MinIO (9000).                          | Containers running healthy, init verified.     |
| **PHASE2-DB**    | 8-Schema Database Baseline     | PostgreSQL partitioned schemas + RLS + Alembic migrations.                                | Baseline migrations applied cleanly.           |
| **PHASE2-AUTH**  | Passwordless Auth & RBAC       | Email & SMS OTP verification, JWT verifier, role guards (`student`, `teacher`, `admin`).  | Unit tests passing across all roles.           |
| **PHASE3-ME**    | User Identity & Settings       | `/v1/me` and `/v1/settings` with GDPR export and deletion OTP.                            | Profile, audit log, and deletion tests pass.   |
| **PHASE4-AI**    | Tutoring & SSE AI Streaming    | Chat engine with dynamic title gen, grounding tools, resilient multi-provider fallback.   | Streaming chunk format & whitelist tests pass. |
| **PHASE5-RAG**   | Notes & Vector Search          | Multi-format upload (PDF/Word/TXT), chunking, 768-dim embeddings, cosine search.          | Upload size, MIME type & cosine tests pass.    |
| **PHASE6-QUIZ**  | Quizzes & Assessment           | AI-generated KCSE/CBC quizzes, notes grounding, authoritative server grading.             | Grading logic & attempt storage tests pass.    |
| **PHASE6-PLAN**  | Study Planner                  | 7-day personalized revision scheduler prioritized by student weaknesses.                  | Generation & completion toggle tests pass.     |
| **PHASE6-ESCL**  | Teacher Escalations            | Student question escalation with teacher review, resolution, and audit logs.              | Escalation queue & resolution tests pass.      |
| **PHASE7-PAY**   | M-Pesa & Payment Ledger        | Daraja STK push integration, callback webhook, idempotent ledger, wallet top-ups.         | STK phone validation & callback tests pass.    |
| **PHASE7-RATE**  | EAT Sliding Window Rate Limits | Atomic Redis rate limiter aligned to UTC+3 (Nairobi midnight reset).                      | Tiered quota enforcement & refund tests pass.  |
| **PHASE8-ADMIN** | Admin Console API              | User management, role elevation/demotion, self-revocation protection, system stats.       | Admin guard & self-revoke tests pass.          |
| **PHASE8-COMM**  | Communications & Outbox        | Contact form, newsletter subscription, transactional outbox email/SMS workers.            | Delivery queue & template tests pass.          |
| **PHASE8-NOTIF** | Notifications Service Layer    | In-app feed, Web Push subscriptions, cron weekly study digest, teacher reply emails.      | Parity tests pass, clean service separation.   |
| **TEST-CLEAN**   | Zero-Warning Test Suite        | Fixed Starlette 422 deprecations, unawaited mock coroutines, and filtered 3rd-party logs. | **178 passed, 0 warnings** in pytest.          |

---

### 🟡 In Progress

| Task ID       | Domain / Module          | Target Description                                                                                                      | Assignee |
| :------------ | :----------------------- | :---------------------------------------------------------------------------------------------------------------------- | :------- |
| **FE-MIG-01** | Frontend Web Client Sync | Centralized `GilaniApiClient` + `endpoints.ts` synced across Student, Teacher, and Admin domains.                       | Olise    |
| **FE-MIG-02** | React Router & UI Parity | All `apps/web` phases (0–8) complete: Student, Teacher, Admin, PWA/Capacitor, lazy-loaded routes, and `docs/frontend/`. | Olise    |
| **SITE-01**   | Public Marketing Site    | Finalize Astro content collections and SEO canonical tags for CBC revision topics.                                      | Olise    |

---

### ⚪ Backlog / Planned

| Task ID         | Domain / Module      | Target Description                                                                | Dependencies          |
| :-------------- | :------------------- | :-------------------------------------------------------------------------------- | :-------------------- |
| **PROD-SEC-01** | Webhook IP Allowlist | Configure reverse proxy to enforce Safaricom Daraja IP CIDR filtering.            | Production deployment |
| **PROD-SOAK**   | Load & Soak Testing  | Execute Locust benchmark simulating 1,000 concurrent students streaming SSE chat. | Staging environment   |
| **PROD-CUT**    | Production Cutover   | Switch DNS, drain legacy routes, activate final database replication catch-up.    | Staging soak approval |

---

## Quality Metrics & Acceptance Gates

- [x] Strict Ruff Linting (`uv run ruff check src/ alembic/`) $\to$ **0 errors**
- [x] Code Formatting (`uv run ruff format src/ alembic/ --check`) $\to$ **100% formatted**
- [x] Static Type Checking (`uv run pyright src/`) $\to$ **0 errors, 0 warnings**
- [x] Full Automated Test Suite (`uv run pytest src/tests -q`) $\to$ **184 passed, 1 skipped**
- [x] Web Type-check, ESLint & Build (`pnpm --filter web exec tsc --noEmit && pnpm --filter web run lint && pnpm --filter web run build`) $\to$ **0 errors, 0 warnings**
