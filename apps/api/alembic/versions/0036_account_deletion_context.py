"""Add narrowly-scoped account-deletion and outbox-worker RLS contexts.

Revision ID: 0036_account_deletion_context
Revises: 0035_teacher_notification_scope
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0036_account_deletion_context"
down_revision: str | Sequence[str] | None = "0035_teacher_notification_scope"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ACCOUNT_DELETION_TABLES = (
    ("identity", "users"),
    ("identity", "user_profiles"),
    ("identity", "user_settings"),
    ("identity", "user_identities"),
    ("identity", "user_roles"),
    ("identity", "guardian_consents"),
    ("identity", "schools"),
    ("identity", "teacher_applications"),
    ("identity", "teacher_profiles"),
    ("identity", "school_memberships"),
    ("identity", "teacher_student_assignments"),
    ("learning", "conversations"),
    ("learning", "messages"),
    ("learning", "message_feedback"),
    ("learning", "quizzes"),
    ("learning", "quiz_attempts"),
    ("learning", "study_plans"),
    ("learning", "study_plan_items"),
    ("learning", "escalations"),
    ("learning", "revision_schedules"),
    ("knowledge", "notes"),
    ("knowledge", "note_chunks"),
    ("knowledge", "global_notes"),
    ("commerce", "payments"),
    ("commerce", "subscriptions"),
    ("commerce", "wallet_accounts"),
    ("commerce", "wallet_ledger_entries"),
    ("commerce", "outbox_events"),
    ("communications", "notifications"),
    ("communications", "notification_logs"),
    ("communications", "revision_reminder_deliveries"),
    ("communications", "contact_messages"),
    ("communications", "newsletter_subscribers"),
    ("analytics", "analytics_events"),
    ("audit", "audit_logs"),
)


def upgrade() -> None:
    # This context is used only after the account owner confirms deletion.
    # It permits erasure across owner-scoped tables without weakening normal
    # owner/admin policies for other requests.
    for schema, table in _ACCOUNT_DELETION_TABLES:
        policy = f"{table}_account_deletion_access"
        op.execute(f'DROP POLICY IF EXISTS "{policy}" ON {schema}.{table}')
        op.execute(
            f"""
            CREATE POLICY "{policy}" ON {schema}.{table}
            FOR ALL
            USING (current_setting('app.service_context', true) = 'account_deletion')
            WITH CHECK (current_setting('app.service_context', true) = 'account_deletion')
            """
        )

    # Outbox payloads contain private account and notification data. This table
    # was not part of the original RLS rollout. Separate worker, admin, and
    # token-status contexts prevent these routes from inheriting full deletion
    # privileges across the rest of the account's data.
    op.execute("ALTER TABLE commerce.outbox_events ENABLE ROW LEVEL SECURITY")
    op.execute('DROP POLICY IF EXISTS "outbox_events_worker_access" ON commerce.outbox_events')
    op.execute(
        """
        CREATE POLICY "outbox_events_worker_access" ON commerce.outbox_events
        FOR ALL
        USING (current_setting('app.service_context', true) = 'outbox_worker')
        WITH CHECK (current_setting('app.service_context', true) = 'outbox_worker')
        """
    )
    op.execute(
        """
        CREATE POLICY "outbox_events_admin_access" ON commerce.outbox_events
        FOR ALL
        USING (current_setting('app.service_context', true) = 'account_deletion_admin')
        WITH CHECK (current_setting('app.service_context', true) = 'account_deletion_admin')
        """
    )
    op.execute(
        """
        CREATE POLICY "outbox_events_status_read" ON commerce.outbox_events
        FOR SELECT
        USING (current_setting('app.service_context', true) = 'account_deletion_status')
        """
    )


def downgrade() -> None:
    for schema, table in _ACCOUNT_DELETION_TABLES:
        policy = f"{table}_account_deletion_access"
        op.execute(f'DROP POLICY IF EXISTS "{policy}" ON {schema}.{table}')
    op.execute('DROP POLICY IF EXISTS "outbox_events_worker_access" ON commerce.outbox_events')
    op.execute('DROP POLICY IF EXISTS "outbox_events_admin_access" ON commerce.outbox_events')
    op.execute('DROP POLICY IF EXISTS "outbox_events_status_read" ON commerce.outbox_events')
    op.execute("ALTER TABLE commerce.outbox_events DISABLE ROW LEVEL SECURITY")
