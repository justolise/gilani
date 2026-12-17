"""Add retry scheduling to the transactional outbox.

Revision ID: 0011_outbox_retry_schedule
Revises: 0010_revision_reminder_delivery
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011_outbox_retry_schedule"
down_revision: str | Sequence[str] | None = "0010_revision_reminder_delivery"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {
        column["name"]
        for column in inspector.get_columns("outbox_events", schema="commerce")
    }
    if "attempts" not in columns:
        op.add_column(
            "outbox_events",
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
            schema="commerce",
        )
    if "next_attempt_at" not in columns:
        op.add_column(
            "outbox_events",
            sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
            schema="commerce",
        )
    indexes = {
        index["name"]
        for index in inspector.get_indexes("outbox_events", schema="commerce")
    }
    if "ix_commerce_outbox_pending_retry" not in indexes:
        op.create_index(
            "ix_commerce_outbox_pending_retry",
            "outbox_events",
            ["status", "next_attempt_at", "created_at"],
            schema="commerce",
        )


def downgrade() -> None:
    op.drop_index(
        "ix_commerce_outbox_pending_retry",
        table_name="outbox_events",
        schema="commerce",
    )
    op.drop_column("outbox_events", "next_attempt_at", schema="commerce")
    op.drop_column("outbox_events", "attempts", schema="commerce")
