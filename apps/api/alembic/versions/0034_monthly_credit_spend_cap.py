"""Add monthly AI credit spend caps to plan entitlements and reservations.

Revision ID: 0034_monthly_credit_cap
Revises: 0033_provider_invoice
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0034_monthly_credit_cap"
down_revision: str | Sequence[str] | None = "0033_provider_invoice"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "plan_entitlements",
        sa.Column("monthly_credit_spend_cap", sa.BigInteger(), nullable=True),
        schema="commerce",
    )
    op.create_check_constraint(
        "ck_plan_entitlements_monthly_credit_spend_cap_nonnegative",
        "plan_entitlements",
        "monthly_credit_spend_cap IS NULL OR monthly_credit_spend_cap >= 0",
        schema="commerce",
    )
    op.create_check_constraint(
        "ck_plan_entitlements_monthly_cap_covers_allowance",
        "plan_entitlements",
        "monthly_credit_spend_cap IS NULL "
        "OR monthly_credit_spend_cap >= monthly_included_credits",
        schema="commerce",
    )

    op.add_column(
        "ai_credit_reservations",
        sa.Column("monthly_credit_spend_cap", sa.BigInteger(), nullable=True),
        schema="commerce",
    )
    op.create_check_constraint(
        "ck_ai_credit_reservations_monthly_credit_spend_cap_nonnegative",
        "ai_credit_reservations",
        "monthly_credit_spend_cap IS NULL OR monthly_credit_spend_cap >= 0",
        schema="commerce",
    )
    op.create_index(
        "ix_ai_credit_reservations_user_created",
        "ai_credit_reservations",
        ["user_id", "created_at"],
        schema="commerce",
    )


def downgrade() -> None:
    op.drop_index(
        "ix_ai_credit_reservations_user_created",
        table_name="ai_credit_reservations",
        schema="commerce",
    )
    op.drop_constraint(
        "ck_ai_credit_reservations_monthly_credit_spend_cap_nonnegative",
        "ai_credit_reservations",
        schema="commerce",
        type_="check",
    )
    op.drop_column(
        "ai_credit_reservations",
        "monthly_credit_spend_cap",
        schema="commerce",
    )
    op.drop_constraint(
        "ck_plan_entitlements_monthly_cap_covers_allowance",
        "plan_entitlements",
        schema="commerce",
        type_="check",
    )
    op.drop_constraint(
        "ck_plan_entitlements_monthly_credit_spend_cap_nonnegative",
        "plan_entitlements",
        schema="commerce",
        type_="check",
    )
    op.drop_column(
        "plan_entitlements",
        "monthly_credit_spend_cap",
        schema="commerce",
    )
