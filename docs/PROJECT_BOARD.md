# GilaniAI Migration & Project Board

**Repository:** `justolise/gilani`
**Active Working Branch:** `chore/complete-migration-readiness`
**Last Updated:** 18 December 2026
**Status Key:**

- 🟢 **DONE / VERIFIED** — Implementation and the stated automated checks are complete; staging and production acceptance are tracked separately.
- 🟡 **IN PROGRESS** — Active implementation or refactoring in flight.
- ⚪ **TODO / PLANNED** — Defined in architecture roadmap, pending start.
- 🔴 **BLOCKED** — Dependent on external live production credential or resource.

---

## Kanban Board Overview

```
┌─────────────────────────────────┬─────────────────────────────────┬─────────────────────────────────┐
│           TODO / BACKLOG        │           IN PROGRESS           │         DONE / VERIFIED         │
├─────────────────────────────────┼─────────────────────────────────┼─────────────────────────────────┤
│ • Production domain cutover     │ • Staging UI / Android sign-off │ • Monorepo pnpm & Turborepo     │
│ • External load soak tests      │   alignment with new endpoints  │ • FastAPI production backend    │
│ • Daraja live Safaricom certs   │ • Deployed domain / rollback checks   │ • 8-schema PostgreSQL + pgvector│
│ • Backup scheduling & restore drill │                                 │ • 100% passwordless OTP auth    │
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
| **TEST-CLEAN**   | Zero-Warning Test Suite        | Fixed Starlette 422 deprecations, unawaited mock coroutines, and filtered 3rd-party logs. | **361 passed, 3 skipped** in latest main CI; 2 DB/Redis integration tests passed. Upstream action/runtime warnings remain.          |

---

### 🟡 In Progress

| Task ID       | Domain / Module          | Target Description                                                                                                      | Assignee |
| :------------ | :----------------------- | :---------------------------------------------------------------------------------------------------------------------- | :------- |
| **FE-MIG-01** | Frontend Web Client Sync | Source migration is present; complete authenticated role smoke tests against staging.                                    | Olise    |
| **FE-MIG-02** | React Router & UI Parity | Source routes, role guards, PWA and lazy loading are present; staging and Android device regression remain.                 | Olise    |
| **SITE-01**   | Public Marketing Site    | Content collections and canonical metadata are present; verify active domain, redirects and deployed sitemap.            | Olise    |

---

### ⚪ Backlog / Planned

| Task ID         | Domain / Module      | Target Description                                                                | Dependencies          |
| :-------------- | :------------------- | :-------------------------------------------------------------------------------- | :-------------------- |
| **PROD-SEC-01** | Webhook IP Allowlist | Configure reverse proxy to enforce Safaricom Daraja IP CIDR filtering.            | Production deployment |
| **PROD-SOAK**   | Load & Soak Testing  | Execute Locust benchmark simulating 1,000 concurrent students streaming SSE chat. | Staging environment   |
| **PROD-BACKUP** | Backup & Restore     | Schedule encrypted backups, configure S3 lifecycle and complete a restore rehearsal. | Bucket, secrets, scheduler |
| **PROD-STAGING** | Staging Acceptance  | Run end-to-end student, teacher, admin and payment smoke tests on isolated data. | Staging environment |
| **PROD-ANDROID** | Android Regression  | Validate login, deep links, SSE, uploads, notifications and navigation on devices. | Staging build/devices |
| **PROD-ROLLBACK** | Rollback Rehearsal | Rehearse application rollback without losing accepted writes or payment idempotency. | Staging rehearsal |
| **PROD-CUT**    | Production Cutover   | Switch DNS, drain legacy routes, activate final database replication catch-up.    | All prior gates + approval |

---

## Quality Metrics & Acceptance Gates

- [x] Strict Ruff Linting (`uv run ruff check src/ alembic/`) $\to$ **0 errors**
- [x] Code Formatting (`uv run ruff format src/ alembic/ --check`) $\to$ **100% formatted**
- [x] Static Type Checking (`uv run pyright src/`) $\to$ **0 errors, 0 warnings**
- [x] Full Automated Test Suite (`uv run pytest src/tests -q`) $\to$ **361 passed, 3 skipped** (latest main CI run 50308673868); DB/Redis integration: 2 passed
- [x] Web Type-check, ESLint & Build (`pnpm --filter web exec tsc --noEmit && pnpm --filter web run lint && pnpm --filter web run build`) $\to$ **0 errors, 0 warnings**


---

## Production readiness — reconciled 18 December 2026

The frontend and marketing-site rows above describe source migration status, not production acceptance. Current source includes the centralized API client, student/teacher/admin routes, frontend parity docs, Astro content collections, canonical metadata and sitemap validation. Remaining manual staging and Android acceptance are tracked separately.

See **[PRODUCTION-READINESS.md](PRODUCTION-READINESS.md)** for the authoritative gate list, run commands and evidence requirements.

| ID | Remaining work | Status | Evidence / dependency |
|---|---|---|---|
| FE-MIG-01/02 | Student, teacher and admin staging smoke tests; Android regression | In progress | Source ported; staging/device evidence not recorded |
| SITE-01 | Verify active deployment, canonical domain, redirects and sitemap | In progress | Astro metadata and sitemap validation exist; active production binding not signed off |
| PROD-SEC-01 | Enforce Safaricom callback IP ranges at reverse proxy | Blocked | App-level allowlist exists; requires official provider CIDRs and proxy configuration |
| PROD-SOAK | Execute 1,000-user SSE load/soak | In progress | Staging-only Locust harness added; staging and synthetic tokens required |
| PROD-BACKUP | Schedule encrypted backups and complete restore rehearsal | In progress | Backup/restore scripts added; bucket, scheduler and successful drill required |
| PROD-DB-SNAPSHOT | Reconcile live Supabase schema | Blocked | Read-only production DB access required |
| PROD-DARAJA | Safaricom production certification | Blocked | Provider approval and production credentials required |
| PROD-STAGING | Full end-to-end staging acceptance | Not started | Isolated staging services and synthetic data required |
| PROD-ROLLBACK | Rehearse application rollback | Not started | Staging rehearsal and evidence required |
| PROD-CUT | DNS/traffic cutover | Blocked | All prior production gates and explicit approval |

The latest main CI run is [50308673868](https://github.com/justolise/gilani/actions/runs/50308673868): 361 Python tests passed, 3 skipped, 2 PostgreSQL/Redis integration tests passed, and all three CI jobs succeeded. This is not a staging or production sign-off. The staging load and backup scripts added on the readiness branch receive syntax checks in CI, but have not yet been run against external services.
