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
