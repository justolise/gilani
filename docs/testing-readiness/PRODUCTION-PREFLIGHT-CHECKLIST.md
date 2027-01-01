# GilaniAI — Pre-Merge & Private-Production Acceptance Checklist

> **Scope & Safety Boundary:** Use this runbook **before** merging PR #247 (`feature/staging-acceptance-readiness-clean` → `main`) or running `alembic upgrade head` against the existing production database. Do **not** enable public registration, `AI_BILLING_ENABLED`, `AI_MODEL_ROUTING_ENABLED`, or `MPESA_ENV=production` during private acceptance testing.

---

## 1. Preserve Current Production State

1. **Record current deployment & revision:**
   - Record the current `main` commit SHA and Render deployment ID.
   - Check the live `alembic_version` table (expected on `main`: `0017_guardian_consent` or earlier):

     ```sql
     SELECT version_num FROM public.alembic_version;
     ```

2. **Take and verify a database backup:**

   ```bash
   pg_dump "$PRODUCTION_DATABASE_MIGRATION_URL" \
     --format=custom \
     --no-owner \
     --no-privileges \
     --file="gilani_pre_pr247_$(date -u +%Y%m%dT%H%M%SZ).dump"
   ```

   Verify the dump is readable and non-empty before proceeding:

   ```bash
   pg_restore --list "gilani_pre_pr247_*.dump" | head -n 40
   ```

---

## 2. Live Database & Role Preflight (Read-Only Checks)

Run these read-only queries against the live database using the migration/admin connection **before** merging PR #247 (`0018`–`0040`, head `0040_deletion_lifecycle_rls`):

1. **Verify existing PostgreSQL roles:**

   ```sql
   SELECT rolname, rolcanlogin, rolbypassrls, rolsuper
   FROM pg_roles
   WHERE rolname IN (
     'gilani_runtime',
     'gilani_outbox_worker',
     'gilani_account_deletion_worker'
   )
   ORDER BY rolname;
   ```

   - `gilani_runtime` should exist (`rolcanlogin = true` or inherited by your runtime login, `rolbypassrls = false`).
   - `gilani_outbox_worker` and `gilani_account_deletion_worker` are created by migration `0040` as `NOLOGIN NOBYPASSRLS` and granted only to the migration/worker role (`current_user` during migration), **never** to `gilani_runtime`.

2. **Verify no colliding objects exist from manual hotfixes:**

   ```sql
   SELECT table_schema, table_name
   FROM information_schema.tables
   WHERE (table_schema = 'identity' AND table_name IN (
     'schools', 'teacher_applications', 'teacher_profiles',
     'school_memberships', 'teacher_student_assignments',
     'account_deletion_requests'
   ))
   OR (table_schema = 'commerce' AND table_name IN (
     'ai_model_catalog', 'ai_model_price_versions', 'plan_entitlements',
     'ai_usage_events', 'ai_credit_reservations', 'ai_task_routing_policies',
     'payment_price_versions', 'ai_provider_spend_limits'
   ))
   ORDER BY table_schema, table_name;
   ```

   All of these should be **absent** if the live DB is cleanly at `0017_guardian_consent`.

3. **Check existing accounts and data:**

   ```sql
   SELECT status, count(*) FROM identity.users GROUP BY status ORDER BY status;
   SELECT count(*) AS payments_count FROM commerce.payments;
   ```

4. **Check migration graph locally (already verified on `0fe1fb7d`):**
   - `alembic heads` → single head: `0040_deletion_lifecycle_rls (head)`
   - `main` is at `0017_guardian_consent`; PR #247 upgrades `0017` → `0040`.

---

## 3. Worker Isolation & Render Environment Overrides

Before deploying PR #247 to the private-acceptance environment, verify these Render environment variables:

| Variable                   | Private Acceptance Value    | Why                                                                                                                                 |
| -------------------------- | --------------------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| `MPESA_ENV`                | `sandbox`                   | `render.yaml` sets `MPESA_ENV: production`; **must** override to `sandbox` with Daraja sandbox credentials before testing payments. |
| `AI_BILLING_ENABLED`       | `false`                     | Keep disabled until `commerce.ai_model_catalog`, `commerce.ai_model_price_versions`, and `commerce.plan_entitlements` are seeded.   |
| `AI_MODEL_ROUTING_ENABLED` | `false`                     | Keep disabled until routing policies are seeded.                                                                                    |
| `DATABASE_URL`             | `gilani_runtime` connection | Least-privilege runtime role (`NOBYPASSRLS`) for FastAPI (`uvicorn`).                                                               |
| `DATABASE_MIGRATION_URL`   | Migration/owner connection  | Used for `alembic upgrade head` (member of `gilani_outbox_worker` and `gilani_account_deletion_worker`).                            |

> **Important Worker Role Note:** `apps/api/src/api/run_services.py` starts both `uvicorn` and `arq api.jobs.worker.WorkerSettings` in one Render service, and `apps/api/src/api/jobs/tasks/outbox_worker.py` uses `async_session_factory()` (`DATABASE_URL`). If `DATABASE_URL` connects as `gilani_runtime`, `outbox_worker` will **not** be able to `SET LOCAL ROLE gilani_outbox_worker` or `gilani_account_deletion_worker` and outbox/account-deletion jobs will fail RLS checks. Provision a separate worker login/process (with `gilani_outbox_worker` and `gilani_account_deletion_worker` membership, never granted to `gilani_runtime`) before testing outbox processing or account deletion.

---

## 4. Restrict Public Access & Prepare Synthetic Test Identities

- [ ] **Restrict public access:** Keep public registration/signups disabled or restricted to your own test allowlist while testing.
- [ ] **Create synthetic test accounts only** (do not use real learner emails, phone numbers, or real M-Pesa accounts):
  - Synthetic Student (`role = student`)
  - Synthetic Independent Teacher (`role = teacher`, approved)
  - Synthetic School Teacher (`role = teacher`, active `school_membership`)
  - Synthetic Admin (`role = admin`)

---

## 5. Private Acceptance Execution Sequence

1. **Run migrations (after backup & preflight):**

   ```bash
   cd apps/api && .venv/bin/alembic upgrade head
   ```

   Verify `SELECT version_num FROM public.alembic_version;` returns `0040_deletion_lifecycle_rls`.

2. **Auth & Role Isolation:**
   - Sign in as synthetic student, teacher, and admin; verify `GET /v1/auth/me`.
   - Confirm student cannot access admin/teacher endpoints or self-promote roles.
3. **Teacher & Admin Workflows:**
   - Submit teacher application → approve as admin → create school membership / student assignment → verify scoped escalation review.
4. **Commerce & M-Pesa (Sandbox only):**
   - Confirm `MPESA_ENV=sandbox`.
   - Initiate checkout → verify price snapshot (`payment_price_version_id`) → send sandbox/duplicate callback → verify single idempotent wallet credit (`payment:{id}:topup`) and matching `wallet_ledger_entries` balance.
5. **AI Tutor & Notes (Flags off):**
   - Verify chat streaming, notes upload/RAG, and quizzes work with `AI_BILLING_ENABLED=false`.
   - Only if testing billing: seed `ai_model_catalog`, `ai_model_price_versions`, and `plan_entitlements`, enable flags for synthetic test accounts, verify reservation + settlement, then reset flags.
6. **Outbox & Account Deletion (Worker role active):**
   - Request deletion OTP for the **synthetic** test student → confirm deletion (`deletion_pending`, `status_token` returned) → poll `GET /v1/settings/deletion-status` → verify outbox worker executes erasure and anonymizes retained financial/audit records.

---

## 6. Rollback & Restore Verification

- [ ] **Test restore** of `gilani_pre_pr247_*.dump` to a scratch database before declaring acceptance complete:

  ```bash
  pg_restore --clean --if-exists --no-owner --no-privileges \
    --dbname="$SCRATCH_DATABASE_URL" "gilani_pre_pr247_*.dump"
  ```

- [ ] **Clean up synthetic test data** (or restore the clean pre-test snapshot) and re-verify environment variables before opening access.
