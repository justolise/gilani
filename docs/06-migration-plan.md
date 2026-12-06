# GilaniAI Migration Execution Plan

## 1. Strategy

Use a separate migration branch. Preserve the current production application until each replacement capability passes parity tests. The database remains Supabase PostgreSQL throughout the initial database-independence work. Do not combine frontend rewrite, backend rewrite, auth replacement and database-host migration into one cutover.

Recommended branch: `migration/portable-postgres-fastapi`.

## 2. Phase 0 — Discovery and contract freeze

Tasks:

- Inventory every TanStack route, server function, API handler and scheduled job.
- Inventory all Supabase `.from()`, `.rpc()`, `.storage`, `.auth` and admin API calls.
- Dump live schema, extensions, policies, roles, grants, triggers, functions, views and cron jobs.
- Inventory all tables referenced by source code.
- Verify secrets/env variable names without exposing values.
- Inventory M-Pesa callback configuration, webhooks and email/SMS/push providers.
- Capture representative API request/response and stream fixtures.
- Identify canonical production domains and hosting regions.

Exit:

- Complete route and data-access inventory.
- Live schema snapshot stored securely.
- Open questions assigned and resolved or explicitly accepted.

## 3. Phase 1 — Monorepo foundation

Create `apps/site`, `apps/web`, `apps/api`, `packages/ui`, `packages/config`, Docker Compose, root workspace and CI. Keep current `src/` as legacy until parity. Confirm package manager choice before switching npm to pnpm; update lockfiles and CI in one controlled change.

Exit:

- All apps scaffold/build.
- CI runs lint, typecheck, tests and builds.
- Local Redis and PostgreSQL parity environment starts.
- No production routes changed.

## 4. Phase 2 — Database foundation and identity

- Introduce SQLAlchemy async engine/session.
- Create `app_users` model and identity provisioning service.
- Design portable RLS functions and roles.
- Build Alembic baseline from verified live schema.
- Test against a scratch independent PostgreSQL database.
- Keep existing Supabase Postgres as active database.
- Do not cut production over to external PostgreSQL.

Exit:

- Same UUIDs map to `app_users`.
- First-login provisioning is idempotent.
- Runtime role is restricted.
- Alembic baseline does not recreate existing objects.
- RLS tests pass.

## 5. Phase 3 — First vertical slice

Migrate low-risk read/write feature such as profile/preferences or conversations:

- API route;
- Pydantic schemas;
- service;
- repository;
- SQLAlchemy models;
- tests;
- frontend API client.

Run old and new implementations in staging against isolated data or compare deterministic fixtures. Do not dual-write production data unless consistency/reconciliation is designed.

Exit:

- parity tests pass;
- authorization tests pass;
- no direct Supabase database calls in the migrated slice.

## 6. Phase 4 — Core tutoring data

Migrate:

- profiles/roles;
- conversations/threads;
- messages and persistence;
- feedback;
- audit events.

Preserve message JSON parts, reasoning/tool annotations and provider metadata. Define retry/concurrency behavior and partial stream persistence.

Exit:

- chat thread CRUD parity;
- message ownership and ordering tests;
- stream protocol compatibility;
- no data loss in simulated disconnects.

## 7. Phase 5 — Notes, RAG and background processing

- Move notes operations to API services.
- Move chunk embedding and summarization into Arq jobs where appropriate.
- Move vector retrieval to repository SQL.
- Preserve 768-dimensional embeddings initially.
- Introduce storage adapter while Supabase Storage remains backend.
- Add deterministic retry/cleanup for partially processed notes.

Exit:

- personal chunks cannot cross user boundaries;
- global corpus remains read-only to students;
- retrieval result quality/evals are acceptable;
- failed jobs retry safely.

## 8. Phase 6 — Quizzes, planner and escalations

Move feature services and persistence behind repositories. Preserve plan limits, quiz schema, weak-topic logic, study plan constraints, escalation states and teacher authorization.

Exit:

- business-rule tests pass;
- owner/teacher/admin permission matrix passes;
- notification outbox works.

## 9. Phase 7 — Rate limits, plans and payments

- Move distributed rate-limit counters to Redis.
- Keep plan configuration in PostgreSQL.
- Preserve East Africa daily reset semantics.
- Make payment processing atomic and idempotent.
- Add payment ledger and outbox.
- Reconcile pending/failed/unknown M-Pesa transactions.

Exit:

- callback replay test produces one credit;
- concurrent callbacks produce one credit;
- payment status and ledger agree;
- Redis outage behavior is explicitly tested.

## 10. Phase 8 — Admin, notifications and remaining routes

Migrate admin dashboards and role changes, contact/newsletter, email, SMS, push, settings, analytics and any remaining business functions. Ensure no admin operation is hidden behind a silent empty response; use consistent 401/403/5xx contracts.

Exit:

- endpoint inventory is fully accounted for;
- admin permission tests pass;
- notification retry and preference behavior pass.

## 11. Phase 9 — Frontend and public-site migration

- Port current React UI to `apps/web` using Vite.
- Preserve TanStack Router/Query and Vercel AI SDK where appropriate.
- Keep Supabase JS only for Auth.
- Keep Capacitor Android project and test its API origin/auth flow.
- Move SEO/public content to Astro only after route redirects and domain decisions are approved.
- Keep all old URLs redirected.

Exit:

- student, teacher and admin parity checklist passes;
- math, chemistry, Mermaid, uploads, PWA and Android regressions pass;
- SEO redirects and canonical metadata pass.

## 12. Phase 10 — Staging soak and production cutover

- Run staging with independent PostgreSQL.
- Use synthetic accounts and anonymized fixtures.
- Load test chat, RAG and payment endpoints.
- Test backup restore and rollback.
- Freeze feature changes for cutover.
- Confirm backups and payment reconciliation.
- Deploy API, web and site in a controlled sequence.
- Keep old deployment available for the agreed rollback window.
- Monitor errors, TTFT, queue depth, DB pool saturation, rate limits and payment callbacks.

## 13. Future database-host migration (separate project gate)

Only after the application is database-provider independent:

1. Select target PostgreSQL host.
2. Verify version, pgvector, TLS, pooling, region, backup/PITR and limits.
3. Restore backup or configure replication.
4. Recreate roles, grants, extensions, functions, policies, triggers and jobs.
5. Compare schema and data.
6. Run full API/RLS/RAG tests against target.
7. Freeze writes and catch up final data.
8. Switch `DATABASE_URL`.
9. Smoke test all critical flows.
10. Retain source database and rollback route until stability sign-off.

## 14. Rollback rules

- Keep old deployment and original Supabase database intact during the initial application migration.
- Prefer additive schema changes.
- Do not delete old columns/tables until no code path uses them and rollback window has expired.
- Avoid two-way dual writes without a reconciliation design.
- Payment events must remain idempotent across old/new service versions.
- Rollback of application code must not require destructive database rollback.
- If a database-host cutover has accepted writes on the target, rollback requires reverse replication or a controlled data reconciliation plan; simply pointing back to the old DB would lose writes.

## 15. Migration tracker

Maintain `MIGRATION.md` with columns:
`ID | Area | Old location | New location | Status | Tests | Owner | Notes`.

Statuses: `not started`, `in progress`, `ported`, `verified`, `blocked`.
