"""Expose durable account-deletion processing state.

Revision ID: 0037_account_deletion_job_status
Revises: 0036_account_deletion_context
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0037_account_deletion_job_status"
down_revision: str | Sequence[str] | None = "0036_account_deletion_context"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    existing = {
        column["name"]
        for column in sa.inspect(op.get_bind()).get_columns("outbox_events", schema="commerce")
    }
    if "processing_stage" not in existing:
        op.add_column(
            "outbox_events",
            sa.Column("processing_stage", sa.String(length=48), nullable=True),
            schema="commerce",
        )
    if "last_error_category" not in existing:
        op.add_column(
            "outbox_events",
            sa.Column("last_error_category", sa.String(length=80), nullable=True),
            schema="commerce",
        )


def downgrade() -> None:
    existing = {
        column["name"]
        for column in sa.inspect(op.get_bind()).get_columns("outbox_events", schema="commerce")
    }
    if "last_error_category" in existing:
        op.drop_column("outbox_events", "last_error_category", schema="commerce")
    if "processing_stage" in existing:
        op.drop_column("outbox_events", "processing_stage", schema="commerce")
