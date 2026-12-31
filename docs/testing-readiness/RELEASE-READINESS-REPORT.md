# GilaniAI — Release Readiness Report

**Readiness Classification:** `IMPLEMENTATION READY` (code, migrations, security boundaries, and local unit/lint/type checks are ready; isolated staging provisioning and CI/staging PostgreSQL execution remain).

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

## Remaining Steps Before Staging Sign-off

1. Commit and push changes to PR #247 so GitHub Actions `PostgreSQL & pgvector Migration Validation` runs `0040_deletion_lifecycle_rls` and the new integration tests.
2. Provision isolated staging PostgreSQL, Redis, Supabase, and M-Pesa sandbox credentials, then execute `.github/workflows/staging-role-acceptance.yml`.
