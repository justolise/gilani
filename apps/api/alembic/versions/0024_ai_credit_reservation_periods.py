"""Add included-credit period snapshots to AI reservations.

Revision ID: 0024_ai_credit_reservation_periods
Revises: 0023_ai_usage_billing_foundation
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0024_ai_credit_res_periods"
down_revision: str | Sequence[str] | None = "0023_ai_usage_billing_foundation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "ai_usage_events",
        sa.Column("quoted_customer_charge_credits_exact", sa.Numeric(20, 10), nullable=True),
        schema="commerce",
    )
    op.create_check_constraint(
        "ck_ai_usage_events_customer_charge_exact_nonnegative",
        "ai_usage_events",
        "quoted_customer_charge_credits_exact IS NULL OR "
        "quoted_customer_charge_credits_exact >= 0",
        schema="commerce",
    )
    op.add_column(
        "ai_credit_reservations",
        sa.Column("included_period_start", sa.Date(), nullable=True),
        schema="commerce",
    )
    op.add_column(
        "ai_credit_reservations",
        sa.Column("included_period_end", sa.Date(), nullable=True),
        schema="commerce",
    )
    op.create_check_constraint(
        "ck_ai_credit_reservations_allocation_matches_reserved_total",
        "ai_credit_reservations",
        "included_credits + purchased_credits = reserved_credits",
        schema="commerce",
    )
    op.create_check_constraint(
        "ck_ai_credit_reservations_settled_not_above_reserved",
        "ai_credit_reservations",
        "settled_credits <= reserved_credits",
        schema="commerce",
    )
    op.create_check_constraint(
        "ck_ai_credit_reservations_valid_status",
        "ai_credit_reservations",
        "status IN ('reserved', 'settled', 'released', 'expired', 'needs_review')",
        schema="commerce",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_ai_usage_events_customer_charge_exact_nonnegative",
        "ai_usage_events",
        schema="commerce",
        type_="check",
    )
    op.drop_column(
        "ai_usage_events",
        "quoted_customer_charge_credits_exact",
        schema="commerce",
    )
    op.drop_constraint(
        "ck_ai_credit_reservations_valid_status",
        "ai_credit_reservations",
        schema="commerce",
        type_="check",
    )
    op.drop_constraint(
        "ck_ai_credit_reservations_settled_not_above_reserved",
        "ai_credit_reservations",
        schema="commerce",
        type_="check",
    )
    op.drop_constraint(
        "ck_ai_credit_reservations_allocation_matches_reserved_total",
        "ai_credit_reservations",
        schema="commerce",
        type_="check",
    )
    op.drop_column("ai_credit_reservations", "included_period_end", schema="commerce")
    op.drop_column("ai_credit_reservations", "included_period_start", schema="commerce")
