"""Add per-learner spaced-repetition schedules.

Revision ID: 0009_spaced_repetition
Revises: 0008_payment_phone_number
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0009_spaced_repetition"
down_revision: str | Sequence[str] | None = "0008_payment_phone_number"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "revision_schedules",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("topic", sa.String(length=200), nullable=False),
        sa.Column("topic_key", sa.String(length=200), nullable=False),
        sa.Column("interval_days", sa.Integer(), server_default="1", nullable=False),
        sa.Column("repetitions", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_accuracy", sa.Float(), nullable=False),
        sa.Column("last_reviewed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("next_review_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["user_id"], ["identity.users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_revision_schedules"),
        sa.UniqueConstraint("user_id", "topic_key", name="uq_revision_schedules_user_topic"),
        schema="learning",
    )
    op.create_index(
        "ix_revision_schedules_due",
        "revision_schedules",
        ["user_id", "next_review_at"],
        unique=False,
        schema="learning",
    )
    op.execute("ALTER TABLE learning.revision_schedules ENABLE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY revision_schedules_owner_policy
        ON learning.revision_schedules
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
                ON learning.revision_schedules TO gilani_runtime;
            END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.execute(
        "DROP POLICY IF EXISTS revision_schedules_owner_policy ON learning.revision_schedules"
    )
    op.drop_index(
        "ix_revision_schedules_due", table_name="revision_schedules", schema="learning"
    )
    op.drop_table("revision_schedules", schema="learning")
