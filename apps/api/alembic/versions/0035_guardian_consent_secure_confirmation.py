"""Restrict guardian-consent confirmation to a narrow SECURITY DEFINER operation.

Revision ID: 0035_guardian_consent_secure
Revises: 0034_monthly_credit_cap
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0035_guardian_consent_secure"
down_revision: str | Sequence[str] | None = "0034_monthly_credit_cap"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # The function owner is changed below to the guardian_consents table owner.
    # A SECURITY DEFINER function owned by that role can update exactly one
    # token-matched row while the runtime role remains subject to normal RLS.
    op.execute(
        """
        CREATE FUNCTION identity.confirm_guardian_consent(
            p_token_hash text,
            p_guardian_name text,
            p_relationship text,
            p_accepted boolean
        )
        RETURNS TABLE (
            out_child_user_id uuid,
            out_consent_status text,
            out_policy_version text,
            out_decision_recorded boolean
        )
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog
        AS $function$
        DECLARE
            v_consent identity.guardian_consents%ROWTYPE;
            v_now timestamptz;
        BEGIN
            IF p_token_hash IS NULL
               OR p_token_hash !~ '^[0-9a-f]{64}$'
               OR p_guardian_name IS NULL
               OR pg_catalog.length(pg_catalog.btrim(p_guardian_name)) < 2
               OR pg_catalog.length(pg_catalog.btrim(p_guardian_name)) > 120
               OR p_relationship IS NULL
               OR p_relationship NOT IN ('parent', 'legal_guardian')
               OR p_accepted IS NULL
            THEN
                RETURN;
            END IF;

            SELECT consent.*
              INTO v_consent
              FROM identity.guardian_consents AS consent
             WHERE consent.token_hash = p_token_hash
             FOR UPDATE;

            IF NOT FOUND THEN
                RETURN;
            END IF;

            -- Evaluate expiry only after the row lock is acquired. now() is
            -- fixed at transaction start and can be stale after lock waits.
            v_now := pg_catalog.clock_timestamp();

            IF v_consent.status <> 'pending' THEN
                RETURN QUERY
                SELECT
                    v_consent.child_user_id,
                    v_consent.status::text,
                    v_consent.policy_version::text,
                    false;
                RETURN;
            END IF;

            IF v_consent.expires_at <= v_now THEN
                UPDATE identity.guardian_consents AS consent
                   SET status = 'expired',
                       updated_at = v_now
                 WHERE consent.id = v_consent.id
                RETURNING consent.* INTO v_consent;

                RETURN QUERY
                SELECT
                    v_consent.child_user_id,
                    v_consent.status::text,
                    v_consent.policy_version::text,
                    false;
                RETURN;
            END IF;

            UPDATE identity.guardian_consents AS consent
               SET status = CASE WHEN p_accepted THEN 'approved' ELSE 'declined' END,
                   guardian_name = pg_catalog.btrim(p_guardian_name),
                   relationship = p_relationship,
                   verified_at = v_now,
                   updated_at = v_now
             WHERE consent.id = v_consent.id
            RETURNING consent.* INTO v_consent;

            RETURN QUERY
            SELECT
                v_consent.child_user_id,
                v_consent.status::text,
                v_consent.policy_version::text,
                true;
        END;
        $function$;
        """
    )

    # Match the function owner to the table owner so RLS cannot hide the
    # token-matched row from the narrowly scoped function.
    op.execute(
        """
        DO $$
        DECLARE
            table_owner name;
        BEGIN
            SELECT pg_catalog.pg_get_userbyid(class.relowner)
              INTO table_owner
              FROM pg_catalog.pg_class AS class
             WHERE class.oid = 'identity.guardian_consents'::regclass;

            EXECUTE pg_catalog.format(
                'ALTER FUNCTION identity.confirm_guardian_consent(text, text, text, boolean) '
                'OWNER TO %I',
                table_owner
            );
        END;
        $$;
        """
    )

    op.execute(
        """
        REVOKE ALL ON FUNCTION
            identity.confirm_guardian_consent(text, text, text, boolean)
        FROM PUBLIC;
        """
    )
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'gilani_runtime') THEN
                GRANT EXECUTE ON FUNCTION
                    identity.confirm_guardian_consent(text, text, text, boolean)
                TO gilani_runtime;
            END IF;
        END;
        $$;
        """
    )

    # Do not let a caller-created custom GUC grant cross-learner access.
    op.execute(
        """
        DROP POLICY IF EXISTS guardian_consent_owner_and_token_access
        ON identity.guardian_consents;
        """
    )
    op.execute(
        """
        CREATE POLICY guardian_consent_owner_access
        ON identity.guardian_consents
        FOR ALL
        USING (child_user_id = app.current_user_id())
        WITH CHECK (child_user_id = app.current_user_id());
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP POLICY IF EXISTS guardian_consent_owner_access
        ON identity.guardian_consents;
        """
    )
    op.execute(
        """
        CREATE POLICY guardian_consent_owner_and_token_access
        ON identity.guardian_consents
        FOR ALL
        USING (
            child_user_id = app.current_user_id()
            OR current_setting('app.service_context', true) = 'guardian_consent'
        )
        WITH CHECK (
            child_user_id = app.current_user_id()
            OR current_setting('app.service_context', true) = 'guardian_consent'
        );
        """
    )
    op.execute(
        """
        DROP FUNCTION IF EXISTS
            identity.confirm_guardian_consent(text, text, text, boolean);
        """
    )
