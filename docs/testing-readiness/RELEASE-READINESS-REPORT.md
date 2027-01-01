# GilaniAI — Release Readiness Report

**Readiness Classification:** `REPOSITORY IMPLEMENTATION VERIFIED — STAGING ACCEPTANCE BLOCKED`.

PR #247's source tree passes the repository CI gates: Python, PostgreSQL/pgvector/RLS, OpenAPI, JavaScript/web/mobile, dependency review and browser E2E. The final consolidated commit must rerun those checks on its exact head. Isolated staging has not been provisioned, so this is not staging acceptance or production approval.

## Summary of Fixes Completed

1. **P0 Financial & Wallet Concurrency** (`apps/api/src/api/db/repositories/commerce_repository.py`, `apps/api/src/tests/integration/test_payment_fulfilment.py`):
   - Replaced read-then-insert `get_or_create_wallet` with atomic `INSERT ... ON CONFLICT (user_id) DO NOTHING`.
   - Replaced Python read-modify-write `wallet.balance_tokens += tokens_to_add` with deterministic `WalletLedgerEntry` idempotency (`payment:{payment_id}:{entry_type}` + `ON CONFLICT DO NOTHING`) and atomic SQL `UPDATE ... SET balance_tokens = balance_tokens + tokens_to_add`.
   - Added PostgreSQL concurrency test `test_concurrent_wallet_credits_and_duplicate_payment_idempotency`.
2. **P0/P1 Account Deletion Security & Dedicated Lifecycle** (`apps/api/alembic/versions/0040_account_deletion_lifecycle_and_rls.py`, `apps/api/src/api/db/models/identity.py`, `settings_service.py`, `outbox_worker.py`, `settings.py`, `admin_account_lifecycle.py`):
   - Replaced forgeable `app.service_context` GUC policies with dedicated `NOLOGIN NOBYPASSRLS` roles (`gilani_account_deletion_worker`, `gilani_outbox_worker`) not granted to `gilani_runtime`.
   - Added dedicated `identity.account_deletion_requests` table with partial unique active-user index, idempotent backfill from `commerce.outbox_events`, and owner/admin/worker RLS policies.
   - Added `SECURITY DEFINER` function `identity.get_account_deletion_status_by_token_hash(text)` for unauthenticated status-token polling without exposing raw `outbox_events`.
   - Added PostgreSQL security boundary test `test_runtime_role_cannot_forge_account_deletion_or_outbox_context`.

## Remaining Repository and Release Gates

1. Re-run all required CI jobs on the final consolidated PR head.
2. Provision isolated staging PostgreSQL, Redis, Supabase Auth/Storage, HTTPS endpoints, the dedicated worker login and provider sandbox credentials.
3. Run the synthetic student/teacher/admin journeys, M-Pesa sandbox replay/idempotency checks and account export/deletion acceptance.
4. Complete Android physical-device smoke and EAS release build verification.
5. Complete the backup restore drill, load/soak test and rollback rehearsal.
6. Obtain explicit approval of data-retention periods and legal-hold behaviour before treating account deletion as legally complete.

`render.yaml` is production configuration only. It declares the dedicated worker credentials for the combined supervisor; `api.run_services` passes them only to Arq and strips them from Uvicorn. A separate staging blueprint and staging services do not currently exist.
