"""Add idempotent delivery state for spaced-repetition reminders.

Revision ID: 0010_revision_reminder_deliveries
Revises: 0009_spaced_repetition
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0010_revision_reminder_deliveries"
down_revision: str | Sequence[str] | None = "0009_spaced_repetition"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "revision_reminder_deliveries",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("schedule_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=False),
        sa.Column("push_status", sa.String(length=24), server_default="skipped", nullable=False),
        sa.Column("push_attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("push_delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_category", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["schedule_id"], ["learning.revision_schedules.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["identity.users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_revision_reminder_deliveries"),
        sa.UniqueConstraint(
            "schedule_id",
            "scheduled_for",
            name="uq_revision_reminder_deliveries_schedule_due",
        ),
        schema="communications",
    )
    op.create_index(
        "ix_revision_reminder_deliveries_pending",
        "revision_reminder_deliveries",
        ["push_status", "next_attempt_at"],
        unique=False,
        schema="communications",
    )
    op.create_index(
        "ix_communications_revision_reminder_deliveries_user_id",
        "revision_reminder_deliveries",
        ["user_id"],
        unique=False,
        schema="communications",
    )

    op.execute(
        "ALTER TABLE communications.revision_reminder_deliveries ENABLE ROW LEVEL SECURITY"
    )
    op.execute(
        """
        CREATE POLICY revision_reminder_deliveries_owner_policy
        ON communications.revision_reminder_deliveries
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
                ON communications.revision_reminder_deliveries TO gilani_runtime;
            END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.execute(
        "DROP POLICY IF EXISTS revision_reminder_deliveries_owner_policy "
        "ON communications.revision_reminder_deliveries"
    )
    op.drop_index(
        "ix_communications_revision_reminder_deliveries_user_id",
        table_name="revision_reminder_deliveries",
        schema="communications",
    )
    op.drop_index(
        "ix_revision_reminder_deliveries_pending",
        table_name="revision_reminder_deliveries",
        schema="communications",
    )
    op.drop_table("revision_reminder_deliveries", schema="communications")
