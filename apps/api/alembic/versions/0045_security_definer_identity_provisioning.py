"""Enforce SECURITY DEFINER functions for pre-auth identity provisioning and scoped email lookup.

Revision ID: 0045_secdef_identity_prov
Revises: 0044_enable_remaining_rls
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0045_secdef_identity_prov"
down_revision: str | Sequence[str] | None = "0044_enable_remaining_rls"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Narrow SECURITY DEFINER function for pre-auth identity resolution and
    #    first-login provisioning before app.user_id is known.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION identity.resolve_or_provision_identity(
            p_issuer text,
            p_subject text,
            p_email text,
            p_email_verified boolean,
            p_candidate_user_id uuid
        )
        RETURNS TABLE (
            out_user_id uuid,
            out_created boolean
        )
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog
        AS $$
        DECLARE
            v_user_id uuid;
            v_created boolean := false;
            v_candidate uuid := p_candidate_user_id;
            v_now timestamptz := clock_timestamp();
        BEGIN
            SELECT ui.user_id
            INTO v_user_id
            FROM identity.user_identities AS ui
            WHERE ui.issuer = p_issuer
              AND ui.subject = p_subject
            LIMIT 1;

            IF v_user_id IS NULL THEN
                PERFORM pg_advisory_xact_lock(
                    hashtextextended(p_issuer || ':' || p_subject, 0)
                );

                SELECT ui.user_id
                INTO v_user_id
                FROM identity.user_identities AS ui
                WHERE ui.issuer = p_issuer
                  AND ui.subject = p_subject
                LIMIT 1;
            END IF;

            IF v_user_id IS NULL THEN
                WHILE EXISTS (
                    SELECT 1 FROM identity.users AS u WHERE u.id = v_candidate
                ) LOOP
                    v_candidate := gen_random_uuid();
                END LOOP;

                INSERT INTO identity.users (
                    id,
                    email,
                    email_verified_at,
                    status,
                    created_at,
                    updated_at
                )
                VALUES (
                    v_candidate,
                    p_email,
                    CASE WHEN p_email_verified THEN v_now ELSE NULL END,
                    'active',
                    v_now,
                    v_now
                )
                ON CONFLICT (id) DO NOTHING;

                INSERT INTO identity.user_identities (
                    id,
                    user_id,
                    issuer,
                    subject,
                    email,
                    created_at
                )
                VALUES (
                    gen_random_uuid(),
                    v_candidate,
                    p_issuer,
                    p_subject,
                    p_email,
                    v_now
                )
                ON CONFLICT ON CONSTRAINT uq_user_identities_issuer_subject DO NOTHING;

                SELECT ui.user_id
                INTO v_user_id
                FROM identity.user_identities AS ui
                WHERE ui.issuer = p_issuer
                  AND ui.subject = p_subject
                LIMIT 1;

                v_created := (v_user_id = v_candidate);
            END IF;

            RETURN QUERY SELECT v_user_id, v_created;
        END;
        $$;

        REVOKE ALL ON FUNCTION identity.resolve_or_provision_identity(
            text, text, text, boolean, uuid
        ) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION identity.resolve_or_provision_identity(
            text, text, text, boolean, uuid
        ) TO gilani_runtime;
        """
    )

    # 2. Narrow SECURITY DEFINER function for verified-user email lookup
    #    (used by teacher/student lookup without exposing identity.users broadly).
    op.execute(
        """
        CREATE OR REPLACE FUNCTION identity.lookup_active_verified_user_by_email(
            p_email text
        )
        RETURNS TABLE (
            out_user_id uuid,
            out_email text
        )
        LANGUAGE sql
        SECURITY DEFINER
        STABLE
        SET search_path = pg_catalog
        AS $$
            SELECT u.id, u.email
            FROM identity.users AS u
            WHERE lower(u.email) = lower(btrim(p_email))
              AND u.status = 'active'
              AND u.email_verified_at IS NOT NULL
            LIMIT 1;
        $$;

        REVOKE ALL ON FUNCTION identity.lookup_active_verified_user_by_email(text) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION identity.lookup_active_verified_user_by_email(text)
            TO gilani_runtime;
        """
    )

    # 3. Replace permissive USING (true) policies from 0044 with strict scoped policies
    #    on identity.users, identity.user_identities, and identity.user_roles.
    #    IMPORTANT: Never call app.current_user_id() inside policies on identity.users
    #    because app.current_user_id() itself queries identity.users (infinite recursion).
    op.execute(
        """
        DROP POLICY IF EXISTS users_runtime_select ON identity.users;
        DROP POLICY IF EXISTS users_runtime_insert ON identity.users;
        DROP POLICY IF EXISTS users_runtime_update ON identity.users;

        CREATE POLICY users_scoped_select ON identity.users
        FOR SELECT
        USING (
            id = NULLIF(current_setting('app.user_id', true), '')::uuid
            OR identity.is_active_administrator(
                NULLIF(current_setting('app.user_id', true), '')::uuid
            )
            OR pg_has_role(current_user, 'gilani_outbox_worker', 'MEMBER')
            OR pg_has_role(current_user, 'gilani_account_deletion_worker', 'MEMBER')
            OR identity.has_teacher_assignment_relationship(
                NULLIF(current_setting('app.user_id', true), '')::uuid, id
            )
            OR identity.has_teacher_assignment_relationship(
                id, NULLIF(current_setting('app.user_id', true), '')::uuid
            )
            OR (
                identity.is_verified_teacher(
                    NULLIF(current_setting('app.user_id', true), '')::uuid
                )
                AND status = 'active'
                AND email_verified_at IS NOT NULL
            )
        );

        CREATE POLICY users_scoped_insert ON identity.users
        FOR INSERT
        WITH CHECK (id = NULLIF(current_setting('app.user_id', true), '')::uuid);

        CREATE POLICY users_scoped_update ON identity.users
        FOR UPDATE
        USING (
            id = NULLIF(current_setting('app.user_id', true), '')::uuid
            OR identity.is_active_administrator(
                NULLIF(current_setting('app.user_id', true), '')::uuid
            )
            OR pg_has_role(current_user, 'gilani_account_deletion_worker', 'MEMBER')
        )
        WITH CHECK (
            id = NULLIF(current_setting('app.user_id', true), '')::uuid
            OR identity.is_active_administrator(
                NULLIF(current_setting('app.user_id', true), '')::uuid
            )
            OR pg_has_role(current_user, 'gilani_account_deletion_worker', 'MEMBER')
        );

        DROP POLICY IF EXISTS user_identities_runtime_select ON identity.user_identities;
        DROP POLICY IF EXISTS user_identities_runtime_insert ON identity.user_identities;
        DROP POLICY IF EXISTS user_identities_runtime_update ON identity.user_identities;

        CREATE POLICY user_identities_scoped_select ON identity.user_identities
        FOR SELECT
        USING (
            user_id = NULLIF(current_setting('app.user_id', true), '')::uuid
            OR identity.is_active_administrator(
                NULLIF(current_setting('app.user_id', true), '')::uuid
            )
        );

        CREATE POLICY user_identities_scoped_insert ON identity.user_identities
        FOR INSERT
        WITH CHECK (
            user_id = NULLIF(current_setting('app.user_id', true), '')::uuid
            OR identity.is_active_administrator(
                NULLIF(current_setting('app.user_id', true), '')::uuid
            )
        );

        CREATE POLICY user_identities_scoped_update ON identity.user_identities
        FOR UPDATE
        USING (
            user_id = NULLIF(current_setting('app.user_id', true), '')::uuid
            OR identity.is_active_administrator(
                NULLIF(current_setting('app.user_id', true), '')::uuid
            )
        )
        WITH CHECK (
            user_id = NULLIF(current_setting('app.user_id', true), '')::uuid
            OR identity.is_active_administrator(
                NULLIF(current_setting('app.user_id', true), '')::uuid
            )
        );

        DROP POLICY IF EXISTS user_roles_runtime_select ON identity.user_roles;
        DROP POLICY IF EXISTS user_roles_runtime_insert ON identity.user_roles;
        DROP POLICY IF EXISTS user_roles_runtime_update ON identity.user_roles;

        CREATE POLICY user_roles_scoped_select ON identity.user_roles
        FOR SELECT
        USING (
            user_id = NULLIF(current_setting('app.user_id', true), '')::uuid
            OR identity.is_active_administrator(
                NULLIF(current_setting('app.user_id', true), '')::uuid
            )
            OR (
                revoked_at IS NULL
                AND (
                    role_key = 'teacher'
                    OR identity.is_verified_teacher(
                        NULLIF(current_setting('app.user_id', true), '')::uuid
                    )
                )
            )
        );

        CREATE POLICY user_roles_scoped_insert ON identity.user_roles
        FOR INSERT
        WITH CHECK (
            identity.is_active_administrator(
                NULLIF(current_setting('app.user_id', true), '')::uuid
            )
            OR (
                user_id = NULLIF(current_setting('app.user_id', true), '')::uuid
                AND role_key = 'student'
            )
        );

        CREATE POLICY user_roles_scoped_update ON identity.user_roles
        FOR UPDATE
        USING (
            identity.is_active_administrator(
                NULLIF(current_setting('app.user_id', true), '')::uuid
            )
        )
        WITH CHECK (
            identity.is_active_administrator(
                NULLIF(current_setting('app.user_id', true), '')::uuid
            )
        );
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP POLICY IF EXISTS user_roles_scoped_update ON identity.user_roles;
        DROP POLICY IF EXISTS user_roles_scoped_insert ON identity.user_roles;
        DROP POLICY IF EXISTS user_roles_scoped_select ON identity.user_roles;
        CREATE POLICY user_roles_runtime_select ON identity.user_roles FOR SELECT USING (true);
        CREATE POLICY user_roles_runtime_insert ON identity.user_roles FOR INSERT WITH CHECK (true);
        CREATE POLICY user_roles_runtime_update ON identity.user_roles
            FOR UPDATE USING (true) WITH CHECK (true);

        DROP POLICY IF EXISTS user_identities_scoped_update ON identity.user_identities;
        DROP POLICY IF EXISTS user_identities_scoped_insert ON identity.user_identities;
        DROP POLICY IF EXISTS user_identities_scoped_select ON identity.user_identities;
        CREATE POLICY user_identities_runtime_select
            ON identity.user_identities FOR SELECT USING (true);
        CREATE POLICY user_identities_runtime_insert
            ON identity.user_identities FOR INSERT WITH CHECK (true);
        CREATE POLICY user_identities_runtime_update
            ON identity.user_identities FOR UPDATE USING (true) WITH CHECK (true);

        DROP POLICY IF EXISTS users_scoped_update ON identity.users;
        DROP POLICY IF EXISTS users_scoped_insert ON identity.users;
        DROP POLICY IF EXISTS users_scoped_select ON identity.users;
        CREATE POLICY users_runtime_select ON identity.users FOR SELECT USING (true);
        CREATE POLICY users_runtime_insert ON identity.users FOR INSERT WITH CHECK (true);
        CREATE POLICY users_runtime_update ON identity.users
            FOR UPDATE USING (true) WITH CHECK (true);

        DROP FUNCTION IF EXISTS identity.lookup_active_verified_user_by_email(text);
        DROP FUNCTION IF EXISTS identity.resolve_or_provision_identity(
            text, text, text, boolean, uuid
        );
        """
    )
