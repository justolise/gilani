"""Require an active account for all user-scoped RLS policies.

Revision ID: 0032_active_account_rls
Revises: 0031_student_learning_data_scope
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0032_active_account_rls"
down_revision: str | Sequence[str] | None = "0031_student_learning_data_scope"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Accounts already suspended/disabled when this migration is deployed must
    # also lose any previously-issued sessions before a later reactivation.
    op.execute(
        """
        UPDATE identity.users
        SET tokens_valid_after = GREATEST(
            COALESCE(tokens_valid_after, '-infinity'::pg_catalog.timestamptz),
            pg_catalog.clock_timestamp()
        )
        WHERE status <> 'active';
        """
    )

    # Revoke existing access tokens whenever an account is deactivated. Keeping
    # the cutoff after reactivation prevents old, unexpired tokens from becoming
    # valid again when status returns to active.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION identity.revoke_sessions_on_deactivation()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog
        AS $function$
        BEGIN
            IF OLD.status = 'active' AND NEW.status <> 'active' THEN
                NEW.tokens_valid_after := GREATEST(
                    COALESCE(
                        NEW.tokens_valid_after,
                        '-infinity'::pg_catalog.timestamptz
                    ),
                    pg_catalog.clock_timestamp()
                );
            END IF;
            RETURN NEW;
        END;
        $function$;

        DROP TRIGGER IF EXISTS trg_revoke_sessions_on_deactivation
            ON identity.users;
        CREATE TRIGGER trg_revoke_sessions_on_deactivation
        BEFORE UPDATE OF status ON identity.users
        FOR EACH ROW
        EXECUTE FUNCTION identity.revoke_sessions_on_deactivation();
        """
    )

    # All existing user-owned and role-scoped policies use this function.
    # Returning NULL for a suspended/disabled account makes those policies
    # deny access even if a stale app.user_id remains on the DB connection.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION app.current_user_id()
        RETURNS uuid
        LANGUAGE sql
        STABLE
        SET search_path = pg_catalog
        AS $function$
            SELECT account.id
            FROM identity.users AS account
            WHERE account.id = NULLIF(
                pg_catalog.current_setting('app.user_id', true),
                ''
            )::uuid
              AND account.status = 'active'
        $function$;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TRIGGER IF EXISTS trg_revoke_sessions_on_deactivation
            ON identity.users;
        DROP FUNCTION IF EXISTS identity.revoke_sessions_on_deactivation();

        CREATE OR REPLACE FUNCTION app.current_user_id()
        RETURNS uuid
        LANGUAGE sql
        STABLE
        SET search_path = pg_catalog
        AS $function$
            SELECT NULLIF(
                pg_catalog.current_setting('app.user_id', true),
                ''
            )::uuid
        $function$;
        """
    )
