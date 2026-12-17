# GilaniAI Phase 1 — Approved Architecture Baseline

**Status:** Approved planning baseline  
**Decision scope:** Phase 1 architecture design, Steps 1–12  
**Prepared:** 28 November 2026  
**Product:** GilaniAI  
**Repository:** `justolise/gilani`

> This document consolidates the decisions explicitly approved by the product owner during Phase 1 architecture planning. It is an architecture and planning baseline, not evidence that implementation, deployment, data migration or production cutover has occurred.

## 1. Decision authority and supersession

This document records newer, explicit product-owner decisions. Where earlier source documents conflict with it, this approved baseline takes precedence for the target architecture.

In particular, older recommendations to retain Supabase Auth or Supabase Storage are superseded:

- Authentication is moving to **ZITADEL Cloud**.
- File storage will use a **provider-neutral S3-compatible storage adapter**; MinIO is the local-development implementation.
- Supabase PostgreSQL will be replaced as a separately controlled database-host migration gate within the overall migration programme.
- The existing application and Supabase environment remain intact during migration until feature parity, reconciliation, cutover approval and rollback requirements are satisfied.

The source documentation remains valuable for current-state findings, product behavior and migration requirements. This document resolves approved target-architecture decisions; it does not silently change verified historical facts.

## 2. Product and architecture objectives

GilaniAI is an AI tutoring and study-support platform for learners in Kenya from basic education through TVET, colleges and universities. Its target education coverage includes CBC, CBE, KCSE, IGCSE, TVET, colleges and universities, subject to verified content coverage, qualification metadata and licensing. It supports students, teachers and administrators.

The target architecture must:

1. Preserve learner accounts, UUIDs, learning history and financial records.
2. Protect minors' personal information and enforce authorized educational access.
3. Provide reliable AI tutoring, streaming, RAG, quizzes, study plans and teacher escalation.
4. Make business data and application behavior independent of Supabase-specific APIs.
5. Support independent deployment and scaling of the public site, study app, API and worker.
6. Keep provider-specific integrations behind replaceable interfaces.
7. Make migration incremental, testable, observable and recoverable.

## 3. Approved decisions register

### Step 1 — High-level architecture

**Approved target:**

- Astro public website.
- React, Vite and TypeScript study application/PWA.
- FastAPI backend.
- PostgreSQL with pgvector.
- SQLAlchemy 2.x and Alembic.
- Redis and Arq background jobs.
- Provider-neutral AI gateway.
- Provider-neutral S3-compatible object-storage adapter.
- Independent identity provider.
- FastAPI modular monolith with a separately deployed worker.
- Four independently deployable application units: site, web, API and worker.

### Step 2 — Identity provider

**Approved provider: ZITADEL Cloud.**

- ZITADEL manages authentication, login sessions, password recovery, email verification and Google login.
- GilaniAI owns application users, profiles, roles, permissions and application data.
- FastAPI validates ZITADEL tokens using OIDC discovery/JWKS, including signature, issuer, audience, expiry and subject.
- Application identity is resolved through `(issuer, subject)` in `identity.user_identities`.
- Preserve existing application UUIDs wherever possible; do not use the external IdP subject as the permanent application ID.
- Do not automatically link accounts solely by matching email. Verify ownership.
- Check Supabase password-hash portability; if hashes cannot be safely migrated, require password reset or reauthentication. Do not assume compatibility.
- Application roles are not trusted from ZITADEL metadata or client-provided values.

### Step 3 — User and role model

Approved identity model includes:

1. `identity.users` — permanent application identity.
2. `identity.user_identities` — external identity mapping (`issuer`, `subject`).
3. `identity.user_profiles` — profile and preferences.
4. `identity.roles` — role definitions.
5. `identity.user_roles` — role assignments and revocation state/history linkage.
6. `identity.permissions` — application capabilities.
7. `identity.role_permissions` — role-to-permission mapping.
8. `identity.user_role_history` — dedicated role-change history.

Additional rules:

- Multiple simultaneous roles are supported, including teacher and admin.
- Existing role keys are `student`, `teacher`, and `admin`.
- Login must never downgrade an existing role.
- Student role assignment occurs only during eligible first-time onboarding.
- Elevated roles require authorized administrative action; no self-assignment.
- Suspension blocks normal application access.
- Role changes record actor, affected user, previous/new role, timestamp and reason.
- Protect the last administrator against accidental removal.
- Account linking requires verified ownership.

### Step 4 — Database architecture

- One independent PostgreSQL database initially, organized by domain schemas.
- SQLAlchemy 2.x async access using `asyncpg`.
- Alembic is the sole active schema migration authority after baseline reconciliation.
- Separate database roles: `gilani_owner`, `gilani_migrator`, `gilani_runtime`, and optional `gilani_readonly`.
- Runtime role is least-privilege and is not superuser or `BYPASSRLS`.
- Apply RLS to sensitive user-owned tables as defense in depth, alongside mandatory FastAPI authorization.
- Set transaction-local user context only from verified application identity and test connection-pool reuse/isolation.
- A shared runtime role setting a custom PostgreSQL GUC is not protection against arbitrary SQL execution or a compromised API. Parameterized SQL, narrow repositories, least privilege and SQL-injection tests remain mandatory.
- Preserve the existing 768-dimensional embedding contract initially. Benchmark IVFFlat against HNSW on the chosen host before selecting production indexing strategy.
- Redis provides cache, distributed rate limits and job queues; PostgreSQL remains authoritative for durable business records.
- Establish encrypted backups, PITR where available, restore drills and defined RPO/RTO before production.
- Preserve the 27 Supabase migrations as historical evidence. Reconcile live schema drift, create and prove an Alembic baseline on a scratch database, then use Alembic as the sole active migration authority.

Domain schemas:

| Schema           | Responsibility                                                                                      |
| ---------------- | --------------------------------------------------------------------------------------------------- |
| `identity`       | Users, identities, profiles, roles and permissions                                                  |
| `learning`       | Conversations, messages, feedback, quizzes, attempts, study plans, study-plan items and escalations |
| `knowledge`      | Personal notes, chunks, shared curriculum resources and embeddings                                  |
| `commerce`       | Payments, subscriptions, wallet accounts, immutable ledger, fulfilments and outbox                  |
| `communications` | Notifications, delivery logs, contact messages and newsletter subscribers                           |
| `analytics`      | Analytics events                                                                                    |
| `audit`          | Audit logs and role-change history                                                                  |
| `extensions`     | Extension objects where supported by the selected PostgreSQL host                                   |

### Step 5 — Entity and relationship design

Approved design direction includes:

- Identity entities listed in Step 3.
- Learning: `conversations`, `messages`, `message_feedback`, `quizzes`, `quiz_attempts`, `study_plans`, `study_plan_items`, `escalations`.
- Knowledge: `notes`, `note_chunks`, `global_notes`, `global_note_chunks`.
- Commerce: `payments`, `subscriptions`, `wallet_accounts`, `wallet_ledger_entries`, `payment_fulfilments`, `outbox_events`.
- Communications: `notifications`, `notification_logs` and outbox delivery.
- Audit: `audit_logs` and `user_role_history`.
- Analytics: `analytics_events`.
- Public communications: `contact_messages`, `newsletter_subscribers`.
- Rate-limit counters belong in Redis; retain database configuration/history only where needed.

Specific approved choices:

- Study-plan tasks use a separate `learning.study_plan_items` table.
- Wallet accounting is immutable ledger-based accounting.
- Role history uses a dedicated `identity.user_role_history` table in addition to general audit logs.

Integrity requirements include owner consistency across parent/child records, exactly-once payment fulfilment, append-only financial ledger and audit history, role protections and database-enforced duplicate escalation prevention.

### Step 6 — Migration mapping and sequence

- Preserve application UUIDs, relationships and historical timestamps wherever possible.
- Keep the current production app operational until replacement parity.
- Use one authoritative writer per capability; no uncontrolled dual writes.
- Map existing Supabase tables into the domain schemas, documenting every transform.
- Create new identity, role-history, permissions, normalized plan-item, subscription, wallet-ledger, payment-fulfilment and outbox entities as required.
- Preserve payment evidence; do not fabricate historical transactions.
- Use clearly identified opening-balance ledger entries when a complete historical ledger cannot be reconstructed.
- Migrate notification history without re-sending historical notifications.
- Validate vector dimensions, indexes and retrieval behavior.
- Reconcile row counts, primary/foreign keys, required fields, timestamps, finance, vectors, authorization and representative user journeys.
- Use a controlled final write freeze and synchronization at cutover.
- Retain source system and rollback capability until stability sign-off.

### Step 7 — API and service boundaries

- FastAPI OpenAPI is the authoritative API contract; generate frontend TypeScript types from it.
- Versioned API prefix: `/v1`.
- FastAPI modular monolith with domain-owned services and repositories.
- Arq worker is a separate deployment using shared application/domain code.
- Domain services own transaction boundaries; repositories do not independently commit.
- Cross-domain operations use explicit interfaces.
- Use ZITADEL Bearer access tokens; FastAPI resolves application identity and permissions from its own database.
- Use UUID strings, UTC ISO timestamps, Pydantic validation, consistent error envelopes and documented pagination.
- Implement the Vercel AI SDK UI message stream protocol directly in FastAPI. A temporary TypeScript bridge is permitted only if needed for a safe migration.
- Use idempotency for chat-turn retries, payments and background jobs.
- `/healthz` is liveness; `/readyz` checks bounded dependencies such as DB and Redis.
- AI gateway centralizes provider/model allowlists, fallback policy, timeout/retry, token/cost accounting, safety and telemetry. No silent unapproved model fallback.
- Storage adapter stores canonical object keys/metadata, not provider-specific signed URLs as durable identity.

Standard error envelope:

```json
{
  "error": {
    "code": "RESOURCE_NOT_FOUND",
    "message": "The requested resource was not found.",
    "request_id": "request-identifier"
  }
}
```

### Step 8 — Security and privacy

- PostgreSQL RLS on sensitive user-owned tables plus mandatory FastAPI authorization.
- Teachers access only explicitly assigned students and approved educational scope; no unrestricted private-conversation access.
- Age-aware onboarding and configurable guardian/school consent workflows, with legal requirements reviewed before launch.
- Category-specific retention and access/export/correction/deletion workflows, while preserving financial and legally required audit records under controlled retention rules.
- Validate JWTs and resolve roles/permissions from the application database.
- Keep credentials server-side and separate by environment.
- Apply safe upload validation, private storage and scoped temporary links.
- Apply AI provider/model allowlists, safety controls and prompt-injection defenses; retrieved content is untrusted.
- Audit role changes, suspension/deletion, privileged admin actions, exports, payments and escalations.
- Review Kenya Data Protection Act 2019 and ODPC requirements with qualified counsel; this architecture document is not legal advice.

### Step 9 — Testing and quality

Approved policy:

- CI must enforce lint, typecheck, unit, integration, contract, build and security checks before merge.
- Relevant AI evaluation results are required for every prompt, model or pipeline change.
- PR E2E smoke tests, nightly full E2E and pre-release staging verification.
- Documented performance targets are initial measurable budgets, validated/refined through benchmarks.

Test coverage includes PostgreSQL/pgvector integration, RLS, identity-context isolation, Alembic upgrades, API contracts, SSE framing, M-Pesa callback concurrency, frontend auth/chat/rendering/upload/mobile, AI golden evaluations, security matrix, load tests and backup restore drills.

Initial performance budgets:

- Chat time-to-first-token below 1.5 seconds p50 under a defined measurement setup.
- Public site Lighthouse mobile 95+.
- Initial web JavaScript below 250 KB gzipped.
- Usable behavior on slow 3G.

These are targets, not guarantees; benchmark methodology and p95/p99 operational metrics must also be defined.

### Step 10 — Deployment and operations

Approved policy:

- Four independently deployable units: Astro site, React/Vite web app, FastAPI API, separate worker.
- Managed PostgreSQL, managed Redis and S3-compatible object storage are the target operational model.
- Provider-neutral container architecture; hosting vendor selection is deferred to documented evaluation.
- Docker-based services, Docker Compose locally and version-controlled infrastructure/deployment configuration.
- Separate local, staging and production environments with isolated credentials and data.
- Private database/cache networking where supported, TLS, least-privilege service credentials and connection-pool limits.
- CI/CD promotion from staging to production, immutable artifacts, backward-compatible migrations and controlled rollback.
- PITR where available, encrypted logical backups, isolated restore tests at least quarterly, and defined RPO/RTO before production.
- Structured logs, request IDs, metrics, traces and alerts; never log secrets or unnecessary student content.
- Operational runbooks for database, Redis, AI, identity, email, payments, secret exposure, data incidents and account deletion.

### Step 11 — Migration execution

- Incremental feature migration with explicit verification gates.
- Controlled initial production data migration followed by final write freeze and synchronization at cutover.
- Keep the existing application intact and operational until replacement parity and cutover approval.
- Formal go/no-go checklist, verified backups, payment reconciliation, controlled rollback window and stability sign-off.
- Do not assume code rollback can reverse database writes. If the target has accepted writes, reconcile or reverse-replicate before reverting.

### Step 12 — Final architecture decisions

- Package manager: **pnpm workspaces**.
- Database-host migration: **included in the overall programme as a separate final gate**.
- Deployment platform: **provider-neutral containers; evaluate vendors separately**.
- Production privacy/legal readiness: **mandatory review before production launch**.

## 4. Target deployment topology

```text
Users / external providers
          |
        HTTPS
          |
   +------+----------------+
   |                       |
Astro public site     React/Vite study app
                           |
                     ZITADEL login/OIDC
                           |
                    FastAPI HTTPS API
                           |
             +-------------+-------------+
             |             |             |
         PostgreSQL     Redis       S3-compatible
         + pgvector     + Arq       object storage
                           |
                     Arq worker
```

The four application units are independently deployable. The worker is a separate runtime deployment but shares the backend codebase and domain services. PostgreSQL, Redis and object storage are supporting managed services, not application units.

## 5. Migration programme and gates

The approved programme is incremental:

1. Repository/monorepo foundation.
2. Independent database and identity foundation.
3. First vertical slice.
4. Core tutoring and conversations.
5. Notes, knowledge and RAG.
6. Quizzes, planner and teacher escalations.
7. Rate limits, plans and payments.
8. Administration and communications.
9. Frontend and public-site migration.
10. Staging, cutover and stabilization.
11. Separate final PostgreSQL-host migration gate.

Each capability must have an inventory, source-to-target mapping, parity criteria, automated tests, data reconciliation evidence and rollback plan. The legacy root `src/` application must not be moved or deleted until parity and cutover approval.

## 6. Architecture constraints and deferred choices

The following remain intentionally unselected and require evidence-based evaluation:

- Specific hosting vendor and deployment region.
- Specific managed PostgreSQL and Redis providers.
- S3-compatible production storage provider.
- Production RPO/RTO numerical values.
- Observability vendor selection.
- Exact production domains, OAuth redirect URIs and email sender domains.
- Detailed legal interpretation and guardian/school consent implementation.
- Final PostgreSQL version, pgvector version, extension schema support and index strategy on selected host.
- Final API endpoint inventory after full source-route audit.

Do not infer these choices from the architecture baseline.

## 7. Architecture approval and implementation status

**Architecture planning:** Approved through Steps 1–12.  
**Implementation:** Not started under this baseline.  
**Database migrations:** None performed under this baseline.  
**Production deployment/cutover:** Not performed.

Implementation must begin with a read-only inspection of the actual repository and current Git state. No files, package manager, production configuration or database should be changed before the implementation plan is reviewed and the baseline is verified against the current checkout.
