# Phase 1 — Database Reconciliation and Staging Preparation

This phase prepares the migration for controlled staging verification. It does not authorize a production schema change, database migration, deployment, or cutover.

## A. Capture the live schema safely

1. Arrange a dedicated read-only PostgreSQL connection for the production Supabase database.
2. Keep the connection string in a local secret manager or protected environment file. Never commit it or send it in chat.
3. Run scripts/capture-schema-snapshot.sh from the repository root.
4. Keep the unredacted report in an approved private location. Review function and view definitions for sensitive literals before sharing a redacted copy.
5. Confirm the report includes the required catalog sections. If scheduled jobs are managed outside pg_cron, export their configuration separately from the relevant provider console.

## B. Reconcile against the portable schema

Compare the snapshot against:

- apps/api/alembic/versions/
- apps/api/src/api/db/models/
- apps/api/src/api/db/ RLS and role setup
- docs/phase-0/route-and-data-inventory.md

Use one row per object or material difference:

| Object / area | Production definition | Portable definition | Difference category | Risk / impact | Resolution | Evidence |
|---|---|---|---|---|---|---|
| Example: learning.message_feedback | To be captured | Alembic/model definition | Unresolved | Ownership/RLS parity | Pending | Snapshot section + migration |

Allowed difference categories:

- **Expected provider-specific object** — intentionally remains tied to Supabase or its extensions.
- **Missing migration** — production object has no equivalent portable migration.
- **Incompatible definition** — columns, types, defaults, constraints, indexes, function or trigger definitions differ.
- **Permission/RLS mismatch** — role attributes, grants, ownership, RLS enabled/forced state or policies differ.
- **Unresolved** — insufficient evidence to classify safely.

Reconciliation must explicitly cover:

- Schemas, extensions and extension placement/version.
- Tables, columns, enum types, defaults, constraints, indexes and sequences.
- Owners, role attributes, grants and default privileges.
- RLS enabled/forced flags and every policy's command, roles, USING and WITH CHECK.
- Triggers and their functions.
- Functions, procedures, views and materialized views.
- Scheduled jobs and external cron/webhook configuration.
- All 20 tables and data-access paths from the Phase 0 inventory.

Do not infer that an object is safe to omit merely because it is not referenced by the current frontend. Confirm database-side dependencies and production usage first.

## C. Staging environment readiness

Create an isolated staging environment with separate resources and credentials:

- PostgreSQL with the required version and pgvector extension.
- Redis with production-like persistence, eviction and timeout settings.
- Private object storage and upload limits.
- Staging auth/email/SMS provider configuration.
- AI provider credentials and an explicitly approved test budget.
- M-Pesa sandbox credentials and callback URL (no live payment credentials).
- API, web and public-site staging origins with TLS.
- Error monitoring, structured logs, metrics and queue visibility.

Use synthetic student, teacher and admin accounts only. Do not copy production learner content, personal data, payment credentials or JWTs into staging. Seed only the minimum fixtures required by the test plan.

## D. Exit criteria

- [ ] Read-only production schema snapshot captured and privately retained.
- [ ] Snapshot sections reviewed; any unavailable catalog areas are recorded.
- [ ] Every production object reconciled against the portable schema or explicitly marked unresolved.
- [ ] message_feedback, RLS, role/grant parity, triggers and scheduled jobs explicitly reviewed.
- [ ] Required Alembic changes proposed in a separate reviewed PR, if needed.
- [ ] Staging resources and provider integrations are isolated and documented.
- [ ] Synthetic role accounts and test quotas are ready.
- [ ] Staging smoke-test plan and responsible operator are agreed.

**No production migration or data modification is part of this phase.** Any schema change must be reviewed, tested on disposable/staging databases, and separately approved before production execution.
