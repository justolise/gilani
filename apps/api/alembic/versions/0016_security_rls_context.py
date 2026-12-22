"""Add scoped admin and trusted-worker RLS policies.

Revision ID: 0016_security_rls_context
Revises: 0015_access_token_revocation
Create Date: 2026-12-22
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0016_security_rls_context"
down_revision: str | Sequence[str] | None = "0015_access_token_revocation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_ADMIN_ROLE_CHECK = """
EXISTS (
    SELECT 1
    FROM identity.user_roles AS user_role
    WHERE user_role.user_id = app.current_user_id()
      AND user_role.role_key = 'admin'
      AND user_role.revoked_at IS NULL
)
"""

_ADMIN_TABLES = (
    ("identity", "user_profiles"),
    ("identity", "user_settings"),
    ("learning", "revision_schedules"),
    ("communications", "revision_reminder_deliveries"),
    ("learning", "conversations"),
    ("learning", "messages"),
    ("learning", "message_feedback"),
    ("learning", "quizzes"),
    ("learning", "quiz_attempts"),
    ("learning", "study_plans"),
    ("learning", "study_plan_items"),
    ("learning", "escalations"),
    ("knowledge", "notes"),
    ("knowledge", "note_chunks"),
    ("commerce", "payments"),
    ("commerce", "subscriptions"),
    ("commerce", "wallet_accounts"),
    ("commerce", "wallet_ledger_entries"),
    ("communications", "notifications"),
)


def upgrade() -> None:
    # These user-owned tables were added after the original RLS baseline.
    for schema, table in (
        ("identity", "user_settings"),
        ("knowledge", "note_chunks"),
    ):
        op.execute(f"ALTER TABLE {schema}.{table} ENABLE ROW LEVEL SECURITY")
        policy = f"{table}_owner_isolation"
        op.execute(f'DROP POLICY IF EXISTS "{policy}" ON {schema}.{table}')
        op.execute(
            f"""
            CREATE POLICY "{policy}" ON {schema}.{table}
            USING (user_id = app.current_user_id())
            WITH CHECK (user_id = app.current_user_id())
            """
        )

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gilani_runtime') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE
                ON identity.user_settings TO gilani_runtime;
            END IF;
        END;
        $$;
        """
    )

    # Admin access is derived from the authoritative role table, never from
    # profile preferences or client-supplied role claims.
    for schema, table in _ADMIN_TABLES:
        policy = f"{table}_admin_access"
        op.execute(f'DROP POLICY IF EXISTS "{policy}" ON {schema}.{table}')
        op.execute(
            f"""
            CREATE POLICY "{policy}" ON {schema}.{table}
            FOR ALL
            USING ({_ADMIN_ROLE_CHECK})
            WITH CHECK ({_ADMIN_ROLE_CHECK})
            """
        )

    # A teacher can read a learner profile only when assigned to that learner's
    # active/recent escalation. The escalation table's own RLS policy narrows
    # the subquery to the same teacher.
    op.execute("DROP POLICY IF EXISTS teacher_assigned_profile_read ON identity.user_profiles")
    op.execute(
        """
        CREATE POLICY teacher_assigned_profile_read ON identity.user_profiles
        FOR SELECT
        USING (
            EXISTS (
                SELECT 1
                FROM identity.user_roles AS user_role
                WHERE user_role.user_id = app.current_user_id()
                  AND user_role.role_key = 'teacher'
                  AND user_role.revoked_at IS NULL
            )
            AND EXISTS (
                SELECT 1
                FROM learning.escalations AS escalation
                WHERE escalation.user_id = user_profiles.user_id
                  AND escalation.reviewer_id = app.current_user_id()
                  AND escalation.status IN ('in_review', 'resolved')
            )
        )
        """
    )

    # Only the cron-authenticated digest worker receives cross-user read access
    # to the three learner-owned tables required for its aggregate query.
    for schema, table in (
        ("identity", "user_profiles"),
        ("identity", "user_settings"),
        ("learning", "messages"),
        ("knowledge", "notes"),
    ):
        policy = f"{table}_weekly_digest_read"
        op.execute(f'DROP POLICY IF EXISTS "{policy}" ON {schema}.{table}')
        op.execute(
            f"""
            CREATE POLICY "{policy}" ON {schema}.{table}
            FOR SELECT
            USING (current_setting('app.service_context', true) = 'weekly_digest')
            """
        )

    # Scheduled revision reminders are dispatched by the trusted worker.
    # The worker uses this context only after it starts its internal job.
    for schema, table, command in (
        ("identity", "user_settings", "ALL"),
        ("learning", "revision_schedules", "SELECT"),
    ):
        policy = f"{table}_revision_reminders_access"
        op.execute(f'DROP POLICY IF EXISTS "{policy}" ON {schema}.{table}')
        check_clause = (
            "WITH CHECK (current_setting('app.service_context', true) = 'revision_reminders')"
            if command == "ALL"
            else ""
        )
        op.execute(
            f"""
            CREATE POLICY "{policy}" ON {schema}.{table}
            FOR {command}
            USING (current_setting('app.service_context', true) = 'revision_reminders')
            {check_clause}
            """
        )

    op.execute(
        """
        DROP POLICY IF EXISTS notifications_revision_reminders_insert
            ON communications.notifications
        """
    )
    op.execute(
        """
        CREATE POLICY notifications_revision_reminders_insert
        ON communications.notifications
        FOR INSERT
        WITH CHECK (
            current_setting('app.service_context', true) = 'revision_reminders'
        )
        """
    )

    op.execute(
        """
        DROP POLICY IF EXISTS revision_reminder_deliveries_worker_access
            ON communications.revision_reminder_deliveries
        """
    )
    op.execute(
        """
        CREATE POLICY revision_reminder_deliveries_worker_access
        ON communications.revision_reminder_deliveries
        FOR ALL
        USING (current_setting('app.service_context', true) = 'revision_reminders')
        WITH CHECK (current_setting('app.service_context', true) = 'revision_reminders')
        """
    )

    # The callback route sets this transaction-local context only after its
    # callback secret and optional source-IP checks have succeeded.
    for schema, table in (
        ("commerce", "payments"),
        ("commerce", "subscriptions"),
        ("commerce", "wallet_accounts"),
        ("commerce", "wallet_ledger_entries"),
    ):
        policy = f"{table}_payment_callback_access"
        op.execute(f'DROP POLICY IF EXISTS "{policy}" ON {schema}.{table}')
        op.execute(
            f"""
            CREATE POLICY "{policy}" ON {schema}.{table}
            FOR ALL
            USING (current_setting('app.service_context', true) = 'payments_callback')
            WITH CHECK (current_setting('app.service_context', true) = 'payments_callback')
            """
        )


def downgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gilani_runtime') THEN
                REVOKE ALL ON identity.user_settings FROM gilani_runtime;
            END IF;
        END;
        $$;
        """
    )

    for schema, table in (("identity", "user_settings"), ("knowledge", "note_chunks")):
        op.execute(f"DROP POLICY IF EXISTS \"{table}_owner_isolation\" ON {schema}.{table}")
        op.execute(f"ALTER TABLE {schema}.{table} DISABLE ROW LEVEL SECURITY")

    for schema, table in _ADMIN_TABLES:
        op.execute(f'DROP POLICY IF EXISTS "{table}_admin_access" ON {schema}.{table}')

    op.execute(
        "DROP POLICY IF EXISTS teacher_assigned_profile_read ON identity.user_profiles"
    )

    for schema, table in (
        ("identity", "user_profiles"),
        ("identity", "user_settings"),
        ("learning", "messages"),
        ("knowledge", "notes"),
    ):
        op.execute(f'DROP POLICY IF EXISTS "{table}_weekly_digest_read" ON {schema}.{table}')

    for schema, table in (
        ("identity", "user_settings"),
        ("learning", "revision_schedules"),
    ):
        op.execute(f'DROP POLICY IF EXISTS "{table}_revision_reminders_access" ON {schema}.{table}')

    op.execute(
        "DROP POLICY IF EXISTS notifications_revision_reminders_insert "
        "ON communications.notifications"
    )
    op.execute(
        "DROP POLICY IF EXISTS revision_reminder_deliveries_worker_access "
        "ON communications.revision_reminder_deliveries"
    )

    for schema, table in (
        ("commerce", "payments"),
        ("commerce", "subscriptions"),
        ("commerce", "wallet_accounts"),
        ("commerce", "wallet_ledger_entries"),
    ):
        op.execute(f'DROP POLICY IF EXISTS "{table}_payment_callback_access" ON {schema}.{table}')
