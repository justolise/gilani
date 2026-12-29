"""Add a narrowly-scoped account-deletion RLS context.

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
    # This transaction-local context is set only by the OTP-confirmed server
    # workflow. It allows the workflow to erase cross-user derived copies while
    # preserving the normal owner/admin RLS policies for every other request.
    for schema, table in _ACCOUNT_DELETION_TABLES:
        policy = f"{table}_account_deletion_access"
        op.execute(f'DROP POLICY IF EXISTS "{policy}" ON {schema}.{table}')
    op.execute(
        'DROP POLICY IF EXISTS "outbox_events_worker_access" ON commerce.outbox_events'
    )
    op.execute("ALTER TABLE commerce.outbox_events DISABLE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY "{policy}" ON {schema}.{table}
            FOR ALL
            USING (current_setting('app.service_context', true) = 'account_deletion')
            WITH CHECK (current_setting('app.service_context', true) = 'account_deletion')
            """
        )

    # Outbox rows contain private payloads and are worker-only. The table was
    # not included in the original RLS rollout, so enable RLS here and grant
    # access only to the worker context or the narrower deletion context.
    op.execute("ALTER TABLE commerce.outbox_events ENABLE ROW LEVEL SECURITY")
    op.execute(
        'DROP POLICY IF EXISTS "outbox_events_worker_access" ON commerce.outbox_events'
    )
    op.execute(
        """
        CREATE POLICY "outbox_events_worker_access" ON commerce.outbox_events
        FOR ALL
        USING (current_setting('app.service_context', true) = 'outbox_worker')
        WITH CHECK (current_setting('app.service_context', true) = 'outbox_worker')
        """
    )


def downgrade() -> None:
    for schema, table in _ACCOUNT_DELETION_TABLES:
        policy = f"{table}_account_deletion_access"
        op.execute(f'DROP POLICY IF EXISTS "{policy}" ON {schema}.{table}')
