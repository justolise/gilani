# Database Portability and PostgreSQL Design

## 1. Objective

Make GilaniAI application data portable across PostgreSQL hosts while retaining Supabase Auth. The application must not require Supabase PostgREST, Supabase-specific database roles, `auth.uid()`, or Supabase RPC endpoints for normal business operations.

## 2. Current schema inventory from tracked migrations

The tracked SQL migrations explicitly create or modify the following application tables:

- `user_roles`
- `profiles`
- `conversations`
- `messages`
- `notes`
- `note_chunks`
- `quizzes`
- `quiz_attempts`
- `study_plans`
- `analytics_events`
- `escalations`
- `audit_logs`
- `contact_messages`
- `rate_limits`
- `payments`
- `notifications`
- `newsletter_subscribers`
- `global_notes`
- `global_note_chunks`

Source code also references `message_feedback`; the inspected migration history does not create this table. The security migration says `message_feedback` already existed in production without a migration or RLS policy. `communications.notification_logs` is now covered by Alembic revision `0006_notification_logs`, which creates the table and user lookup index when absent while tolerating databases where the table already exists. **VERIFY** the live schema and migration history for `message_feedback` and every other referenced table before treating migration history as live-schema parity.

Other fields are added by later migrations, including note processing status/file metadata, profile preferences JSONB, escalation draft/realtime changes, email verification/onboarding fields and plan/rate-limit changes. Build the final catalogue from live `pg_catalog`/`information_schema`, not from this summary.

## 3. Critical identity decoupling

### Current blocker

Many tables reference `auth.users(id)`. The initial migration also installs `on_auth_user_created` on `auth.users` and uses `handle_new_user()` to create profiles and student roles.

An independent PostgreSQL host will not contain Supabase's Auth schema or trigger.

### Target identity model

```sql
CREATE TABLE app_users (
    id uuid PRIMARY KEY,               -- Supabase Auth UUID
    email text,
    email_verified_at timestamptz,
    status text NOT NULL DEFAULT 'active',
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
```

- `app_users.id` equals the external Supabase Auth UUID.
- It deliberately has no FK to `auth.users`.
- User-owned application tables reference `app_users(id)`.
- Keep external identity provider metadata separate from application profile/role data.
- Never reuse an ID for another identity.
- Account deletion must coordinate Auth and application data with a retryable workflow.

### Provisioning flow

1. Verify Supabase token.
2. Read `sub`, issuer, audience, email and verified claims.
3. In one transaction, upsert `app_users` by ID.
4. Create profile if missing.
5. Assign student role only if no role exists.
6. Commit.
7. Continue request with application principal.

If profile provisioning fails, fail the request with a retryable server error; do not let a partially provisioned user act as an unknown role.

## 4. SQLAlchemy and connection management

Use SQLAlchemy 2.x async engine with `asyncpg`. Create one engine/session factory per process, not per request. Configure:

- `pool_size` and `max_overflow` according to deployment concurrency.
- `pool_pre_ping`.
- connect/statement timeouts.
- TLS verification for hosted databases.
- explicit transaction boundaries.
- bounded connection pools for serverless/container scaling.

Use two connection URLs:

- `DATABASE_URL`: runtime role, restricted permissions, RLS enabled.
- `DATABASE_MIGRATION_URL`: migration/deployment role, not available to normal API workers.

Do not expose either URL to frontend build variables.

## 5. Repository layer

Feature services call repositories, not SQLAlchemy sessions or Supabase SDK directly.

Suggested repositories:

- `users_repository`
- `profiles_repository`
- `roles_repository`
- `conversations_repository`
- `messages_repository`
- `notes_repository`
- `vector_repository`
- `quizzes_repository`
- `study_plans_repository`
- `escalations_repository`
- `payments_repository`
- `wallet_repository`
- `notifications_repository`
- `rate_limits_repository` only for configuration/audit, not runtime counters
- `admin_repository`
- `audit_repository`

Repository methods should represent business operations and return typed domain objects. Avoid generic untyped query builders in services.

## 6. Portable RLS

### Database roles

Create explicit roles on every PostgreSQL host:

- `gilani_owner`: owns schema/objects; never used by API.
- `gilani_migrator`: migration role; used only by deployment pipeline.
- `gilani_runtime`: runtime role; no superuser, no `BYPASSRLS`, least-privilege grants.
- Optional read-only reporting role.

Do not depend on Supabase `authenticated`, `anon` or `service_role` roles after moving the application database.

### Application identity context

Use a transaction-local setting populated only after JWT verification:

```sql
CREATE SCHEMA IF NOT EXISTS app;

CREATE OR REPLACE FUNCTION app.current_user_id()
RETURNS uuid
LANGUAGE sql
STABLE
AS $$
  SELECT NULLIF(current_setting('app.user_id', true), '')::uuid
$$;
```

Within the same SQLAlchemy transaction:

```sql
SELECT set_config('app.user_id', :verified_user_id, true);
```

`true` means transaction-local. The API must use one transaction for setting identity and all protected queries. Ensure cleanup/rollback on every path and test pooled connection reuse.

### Important security limitation

A shared runtime database role can set a custom PostgreSQL setting. Therefore this pattern protects against accidental cross-user query omissions but does not defend against arbitrary SQL execution or a compromised API that can issue arbitrary SQL. It is not equivalent to independently authenticated per-user database sessions.

Mitigations:

- parameterized SQL only;
- no user-controlled SQL identifiers/fragments;
- narrow repository methods;
- strict API authorization;
- least-privilege grants;
- no runtime `BYPASSRLS`;
- SQL injection testing;
- optional per-tenant DB roles or stronger identity propagation if the threat model requires it.

### Policy conversion

- Inventory every current policy and its command (`SELECT`, `INSERT`, `UPDATE`, `DELETE`, `ALL`).
- Translate `auth.uid()` to `app.current_user_id()`.
- Translate role checks to a safe app-owned function or explicit role table predicate.
- Review broad teacher read access.
- Preserve append-only payment/audit restrictions.
- Do not mechanically replace all policies with a single owner check.
- Test both `USING` and `WITH CHECK` for writes.
- Ensure security-definer functions have fixed safe `search_path`.

## 7. Supabase-specific schema dependencies

### `auth.users` references and trigger

Replace with `app_users` references and API provisioning. Remove auth trigger dependency from the portable application schema only after a tested transition.

### pgvector

- Require `vector` extension on target host.
- Preserve 768 dimensions initially.
- Confirm extension schema (`extensions` versus `public`) and operators are resolvable.
- Confirm index type/operator support.
- Benchmark IVFFlat or HNSW on target host.
- Keep vector SQL inside `vector_repository`.
- Do not expose Supabase RPC as the RAG interface.

### SQL functions

Migrate business functions to SQLAlchemy transactions where practical:

- `upsert_rate_limit`, `decrement_rate_limit`, `peek_rate_limit`: move runtime counters to Redis; retain database plan configuration.
- `match_note_chunks`, `match_global_note_chunks`: use vector repository SQL.
- `has_role`: replace with app-owned role lookup/service or safe DB function.
- `handle_new_user`: replace with API provisioning.
- `increment_topup_tokens`: inspect whether it exists in live schema; code references it, but it was not found in the inspected migration files.

### Triggers and scheduled jobs

Inventory all triggers and cron jobs. Recreate only those still required. Move application workflows to API/Arq where it improves portability, but preserve database invariants with constraints/transactions.

## 8. Alembic migration ownership

The existing 27 Supabase SQL migrations are historical source material and must be preserved.

Transition:

1. Dump live schema and extensions.
2. Compare live schema to tracked migration history.
3. Resolve drift and undocumented objects.
4. Create an Alembic baseline representing the real schema.
5. Prove baseline on a scratch database.
6. Mark the baseline as applied to the existing database only after exact equivalence checks.
7. From then on, Alembic owns application schema changes.
8. Keep Supabase-specific Auth/Storage configuration separate.
9. Do not run Supabase CLI and Alembic against the same objects concurrently.

Raw SQL Alembic revisions may be used for policies, functions, extensions and indexes that are not represented by ORM autogeneration. Every migration must include downgrade strategy or explicitly document why it is irreversible.

## 9. Transaction boundaries

Use a transaction for:

- application user provisioning;
- conversation + initial message consistency where required;
- message persistence and usage event linkage;
- note status/chunk updates where atomicity is required;
- payment completion + wallet/plan credit + ledger + outbox;
- escalation state transition + audit/outbox;
- admin role change + audit.

Never hold a DB transaction open during a long AI model stream. Persist pre-stream state, stream outside the DB transaction, then persist completion/partial result in short transactions.

## 10. Provider migration checklist

A future host must support:

- compatible PostgreSQL major version;
- pgvector version and required index types;
- required extensions and schemas;
- TLS and connection pooling;
- required transaction semantics and isolation;
- backups/PITR and restore testing;
- sufficient connections/storage/IOPS;
- region and data-residency requirements;
- observability and maintenance windows.

Migration process: full backup/restore or logical replication, schema/object validation, row-count/checksum reconciliation, staged read/write test, controlled write freeze/catch-up, cutover, smoke test, rollback window.
