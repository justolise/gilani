"""Create communications.notification_logs for durable delivery auditing.

Revision ID: 0006_notification_logs
Revises: 0005_harden_rls_and_search_path
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006_notification_logs"
down_revision: str | Sequence[str] | None = "0005_harden_rls_and_search_path"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "notification_logs"
INDEX = "ix_communications_notification_logs_user_id"


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS communications")
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table(TABLE, schema="communications"):
        op.create_table(
            TABLE,
            sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("channel", sa.String(length=24), nullable=False),
            sa.Column("status", sa.String(length=24), nullable=False),
            sa.Column("error_category", sa.String(length=64), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            schema="communications",
        )

    inspector = sa.inspect(bind)
    indexes = {index["name"] for index in inspector.get_indexes(TABLE, schema="communications")}
    if INDEX not in indexes:
        op.create_index(
            INDEX,
            TABLE,
            ["user_id"],
            unique=False,
            schema="communications",
        )


def downgrade() -> None:
    # Keep delivery history intact on rollback. The table may have existed
    # before this revision, so dropping it could destroy production audit data.
    pass
