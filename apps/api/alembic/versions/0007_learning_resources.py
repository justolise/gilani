"""Add publication, access and licensing metadata for global resources.

Revision ID: 0007_learning_resources
Revises: 0006_notification_logs
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007_learning_resources"
down_revision: str | Sequence[str] | None = "0006_notification_logs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "global_notes"
SCHEMA = "knowledge"

COLUMNS = (
    sa.Column("description", sa.Text(), nullable=True),
    sa.Column("topic", sa.String(length=120), nullable=True),
    sa.Column("module", sa.String(length=120), nullable=True),
    sa.Column("resource_type", sa.String(length=32), nullable=False, server_default="notes"),
    sa.Column("publication_status", sa.String(length=24), nullable=False, server_default="draft"),
    sa.Column("access_type", sa.String(length=24), nullable=False, server_default="restricted"),
    sa.Column("file_name", sa.String(length=255), nullable=True),
    sa.Column("content_type", sa.String(length=127), nullable=True),
    sa.Column("file_size_bytes", sa.BigInteger(), nullable=True),
    sa.Column("academic_year", sa.Integer(), nullable=True),
    sa.Column("language", sa.String(length=12), nullable=False, server_default="en"),
    sa.Column("license_name", sa.String(length=120), nullable=True),
    sa.Column("license_url", sa.String(length=1024), nullable=True),
    sa.Column("source_attribution", sa.Text(), nullable=True),
    sa.Column("redistribution_allowed", sa.Boolean(), nullable=False, server_default=sa.false()),
    sa.Column("uploaded_by", postgresql.UUID(as_uuid=True), nullable=True),
)


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = {column["name"] for column in inspector.get_columns(TABLE, schema=SCHEMA)}

    for column in COLUMNS:
        if column.name not in existing:
            op.add_column(TABLE, column, schema=SCHEMA)

    inspector = sa.inspect(bind)
    foreign_keys = {
        fk["name"] for fk in inspector.get_foreign_keys(TABLE, schema=SCHEMA) if fk.get("name")
    }
    if "fk_global_notes_uploaded_by_users" not in foreign_keys:
        op.create_foreign_key(
            "fk_global_notes_uploaded_by_users",
            TABLE,
            "users",
            ["uploaded_by"],
            ["id"],
            source_schema=SCHEMA,
            referent_schema="identity",
            ondelete="SET NULL",
        )

    indexes = {index["name"] for index in inspector.get_indexes(TABLE, schema=SCHEMA)}
    if "ix_global_notes_public_catalog" not in indexes:
        op.create_index(
            "ix_global_notes_public_catalog",
            TABLE,
            ["publication_status", "access_type", "curriculum", "subject", "level"],
            schema=SCHEMA,
        )


def downgrade() -> None:
    op.drop_index("ix_global_notes_public_catalog", table_name=TABLE, schema=SCHEMA)
    op.drop_constraint(
        "fk_global_notes_uploaded_by_users",
        TABLE,
        schema=SCHEMA,
        type_="foreignkey",
    )
    op.drop_column(TABLE, "uploaded_by", schema=SCHEMA)
    for name in reversed([column.name for column in COLUMNS if column.name != "uploaded_by"]):
        op.drop_column(TABLE, name, schema=SCHEMA)
