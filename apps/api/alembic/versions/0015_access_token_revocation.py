"""Add database-backed access-token revocation.

Revision ID: 0015_access_token_revocation
Revises: 0014_pgvector_public_schema
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015_access_token_revocation"
down_revision: str | Sequence[str] | None = "0014_pgvector_public_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {
        column["name"]
        for column in inspector.get_columns("users", schema="identity")
    }
    if "tokens_valid_after" not in columns:
        op.add_column(
            "users",
            sa.Column("tokens_valid_after", sa.DateTime(timezone=True), nullable=True),
            schema="identity",
        )


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {
        column["name"]
        for column in inspector.get_columns("users", schema="identity")
    }
    if "tokens_valid_after" in columns:
        op.drop_column("users", "tokens_valid_after", schema="identity")
