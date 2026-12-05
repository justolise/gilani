"""Add type and link columns to communications.notifications table.

Revision ID: 0003_notifications_type_link
Revises: 0002_add_user_settings_table
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_notifications_type_link"
down_revision: str | Sequence[str] | None = "0002_add_user_settings_table"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing_cols = {
        col["name"] for col in insp.get_columns("notifications", schema="communications")
    }

    if "type" not in existing_cols:
        op.add_column(
            "notifications",
            sa.Column("type", sa.String(32), nullable=False, server_default="info"),
            schema="communications",
        )
    if "link" not in existing_cols:
        op.add_column(
            "notifications",
            sa.Column("link", sa.String(512), nullable=True),
            schema="communications",
        )


def downgrade() -> None:
    op.drop_column("notifications", "link", schema="communications")
    op.drop_column("notifications", "type", schema="communications")
