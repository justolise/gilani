"""Persist the payer phone number on each M-Pesa payment intent.

Revision ID: 0008_payment_phone_number
Revises: 0007_learning_resources
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_payment_phone_number"
down_revision: str | Sequence[str] | None = "0007_learning_resources"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {
        column["name"]
        for column in inspector.get_columns("payments", schema="commerce")
    }
    if "phone_number" not in columns:
        # Nullable to preserve existing payment history; all new API-created
        # payment intents populate this value.
        op.add_column(
            "payments",
            sa.Column("phone_number", sa.String(length=16), nullable=True),
            schema="commerce",
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {
        column["name"]
        for column in inspector.get_columns("payments", schema="commerce")
    }
    if "phone_number" in columns:
        op.drop_column("payments", "phone_number", schema="commerce")
