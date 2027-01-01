-- GilaniAI Phase 4: Direct-login runtime RLS & privilege verification.
--
-- Usage (connect directly as gilani_api, NEVER as postgres or supabase_admin):
--   psql "$GILANI_API_DATABASE_URL" -v ON_ERROR_STOP=1 -v test_user_id='' -f scripts/db/verify-runtime-rls.sql
--
-- Optional: pass a synthetic/test user UUID to verify positive owner isolation:
--   psql "$GILANI_API_DATABASE_URL" -v ON_ERROR_STOP=1 -v test_user_id='<uuid>' -f scripts/db/verify-runtime-rls.sql
--
-- All checks run inside a transaction that rolls back cleanly.

BEGIN;

-- 1. Verify direct login identity and least-privilege role boundaries.
DO $$
DECLARE
    v_super boolean;
    v_bypass boolean;
    v_createrole boolean;
    v_createdb boolean;
BEGIN
    IF current_user <> 'gilani_api' THEN
        RAISE EXCEPTION 'Must connect directly as gilani_api (connected as %)', current_user;
    END IF;

    SELECT rolsuper, rolbypassrls, rolcreaterole, rolcreatedb
    INTO v_super, v_bypass, v_createrole, v_createdb
    FROM pg_roles
    WHERE rolname = current_user;

    IF v_super OR v_bypass OR v_createrole OR v_createdb THEN
        RAISE EXCEPTION 'gilani_api must not have admin or BYPASSRLS attributes';
    END IF;

    IF pg_has_role(current_user, 'gilani_outbox_worker', 'MEMBER')
       OR pg_has_role(current_user, 'gilani_account_deletion_worker', 'MEMBER')
       OR pg_has_role(current_user, 'gilani_owner', 'MEMBER') THEN
        RAISE EXCEPTION 'gilani_api must not be a member of worker or owner roles';
    END IF;

    RAISE NOTICE '1. Identity & membership check passed (current_user=%).', current_user;
END
$$;

-- 2. Verify unset app.user_id sees 0 isolated rows.
DO $$
DECLARE
    v_profiles bigint;
    v_convs bigint;
    v_msgs bigint;
    v_payments bigint;
BEGIN
    SELECT count(*) INTO v_profiles FROM identity.user_profiles;
    SELECT count(*) INTO v_convs FROM learning.conversations;
    SELECT count(*) INTO v_msgs FROM learning.messages;
    SELECT count(*) INTO v_payments FROM commerce.payments;

    IF v_profiles <> 0 OR v_convs <> 0 OR v_msgs <> 0 OR v_payments <> 0 THEN
        RAISE EXCEPTION
            'Unauthenticated session leaked rows: profiles=%, convs=%, msgs=%, payments=%',
            v_profiles, v_convs, v_msgs, v_payments;
    END IF;

    RAISE NOTICE '2. Unset app.user_id isolation passed (0 rows visible).';
END
$$;

-- 3. Optional positive owner isolation when test_user_id is supplied.
SELECT set_config('app.user_id', NULLIF(:'test_user_id', ''), true) AS configured_user_id;

DO $$
DECLARE
    v_ctx text := NULLIF(current_setting('app.user_id', true), '');
    v_uid uuid;
    v_own bigint;
    v_other bigint;
BEGIN
    IF v_ctx IS NULL THEN
        RAISE NOTICE '3. Skipping positive owner isolation check (pass -v test_user_id=<uuid> to run).';
        RETURN;
    END IF;

    v_uid := v_ctx::uuid;
    SELECT count(*) INTO v_own FROM learning.conversations WHERE user_id = v_uid;
    SELECT count(*) INTO v_other FROM learning.conversations WHERE user_id <> v_uid;

    IF v_other <> 0 THEN
        RAISE EXCEPTION 'Cross-user leakage detected: other_count=%', v_other;
    END IF;

    RAISE NOTICE '3. Positive owner isolation passed (own_count=%, other_count=0).', v_own;
END
$$;

-- 4. Verify denied writes and denied worker-role switching.
DO $$
BEGIN
    BEGIN
        UPDATE audit.audit_logs SET action = 'tamper' WHERE false;
        RAISE EXCEPTION 'Expected insufficient_privilege on audit.audit_logs UPDATE';
    EXCEPTION WHEN insufficient_privilege THEN
        RAISE NOTICE '4a. Denied UPDATE on audit.audit_logs (insufficient_privilege).';
    END;

    BEGIN
        UPDATE commerce.wallet_ledger_entries SET delta_tokens = 0 WHERE false;
        RAISE EXCEPTION 'Expected insufficient_privilege on commerce.wallet_ledger_entries UPDATE';
    EXCEPTION WHEN insufficient_privilege THEN
        RAISE NOTICE '4b. Denied UPDATE on commerce.wallet_ledger_entries (insufficient_privilege).';
    END;

    BEGIN
        DELETE FROM commerce.payments WHERE false;
        RAISE EXCEPTION 'Expected insufficient_privilege on commerce.payments DELETE';
    EXCEPTION WHEN insufficient_privilege THEN
        RAISE NOTICE '4c. Denied DELETE on commerce.payments (insufficient_privilege).';
    END;

    BEGIN
        UPDATE commerce.payments SET amount_kes = 0 WHERE false;
        RAISE EXCEPTION 'Expected insufficient_privilege on commerce.payments.amount_kes UPDATE';
    EXCEPTION WHEN insufficient_privilege THEN
        RAISE NOTICE '4d. Denied UPDATE on non-allowlisted commerce.payments.amount_kes (insufficient_privilege).';
    END;

    BEGIN
        EXECUTE 'SET LOCAL ROLE gilani_outbox_worker';
        RAISE EXCEPTION 'Expected insufficient_privilege for SET LOCAL ROLE gilani_outbox_worker';
    EXCEPTION WHEN insufficient_privilege THEN
        RAISE NOTICE '4e. Denied SET LOCAL ROLE gilani_outbox_worker (insufficient_privilege).';
    END;

    BEGIN
        EXECUTE 'SET LOCAL ROLE gilani_account_deletion_worker';
        RAISE EXCEPTION 'Expected insufficient_privilege for SET LOCAL ROLE gilani_account_deletion_worker';
    EXCEPTION WHEN insufficient_privilege THEN
        RAISE NOTICE '4f. Denied SET LOCAL ROLE gilani_account_deletion_worker (insufficient_privilege).';
    END;
END
$$;

ROLLBACK;
