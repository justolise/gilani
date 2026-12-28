"""Store exact decimal customer credit quotes for operation-level rounding.

Revision ID: 0025_exact_ai_credit_quotes
Revises: 0024_ai_credit_settlement_controls
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0025_exact_ai_credit_quotes"
down_revision: str | Sequence[str] | None = "0024_ai_credit_settlement_controls"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "ai_usage_events",
        sa.Column("quoted_customer_charge_exact", sa.Numeric(20, 10), nullable=True),
        schema="commerce",
    )
    op.create_check_constraint(
        "ck_ai_usage_events_exact_customer_charge_nonnegative",
        "ai_usage_events",
        "quoted_customer_charge_exact IS NULL OR quoted_customer_charge_exact >= 0",
        schema="commerce",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_ai_usage_events_exact_customer_charge_nonnegative",
        "ai_usage_events",
        schema="commerce",
        type_="check",
    )
    op.drop_column(
        "ai_usage_events",
        "quoted_customer_charge_exact",
        schema="commerce",
    )
