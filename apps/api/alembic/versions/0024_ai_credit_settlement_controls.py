"""Add explicit billing activation and auditable AI credit settlement state.

Revision ID: 0024_ai_credit_settlement_controls
Revises: 0023_ai_usage_billing_foundation
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0024_ai_credit_settlement_controls"
down_revision: str | Sequence[str] | None = "0023_ai_usage_billing_foundation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "plan_entitlements",
        sa.Column("billing_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        schema="commerce",
    )
    op.add_column(
        "wallet_accounts",
        sa.Column("billing_hold", sa.Boolean(), nullable=False, server_default=sa.false()),
        schema="commerce",
    )
    op.add_column(
        "ai_credit_reservations",
        sa.Column("unpaid_credits", sa.BigInteger(), nullable=False, server_default="0"),
        schema="commerce",
    )
    op.add_column(
        "ai_credit_reservations",
        sa.Column("plan_key", sa.String(64), nullable=False, server_default="free"),
        schema="commerce",
    )
    op.add_column(
        "ai_credit_reservations",
        sa.Column("included_period_end", sa.Date(), nullable=True),
        schema="commerce",
    )
    op.create_check_constraint(
        "ck_ai_credit_reservations_valid_status",
        "ai_credit_reservations",
        "status IN ('reserved', 'settled', 'released', 'expired', 'needs_review')",
        schema="commerce",
    )
    op.create_check_constraint(
        "ck_ai_credit_reservations_unpaid_credits_nonnegative",
        "ai_credit_reservations",
        "unpaid_credits >= 0",
        schema="commerce",
    )
    op.add_column(
        "wallet_ledger_entries",
        sa.Column("ai_credit_reservation_id", postgresql.UUID(as_uuid=True), nullable=True),
        schema="commerce",
    )
    op.create_foreign_key(
        "fk_wallet_ledger_entries_ai_credit_reservation_id_ai_credit_reservations",
        "wallet_ledger_entries",
        "ai_credit_reservations",
        ["ai_credit_reservation_id"],
        ["id"],
        source_schema="commerce",
        referent_schema="commerce",
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_wallet_ledger_entries_ai_credit_reservation_id",
        "wallet_ledger_entries",
        ["ai_credit_reservation_id"],
        schema="commerce",
    )


def downgrade() -> None:
    op.drop_index(
        "ix_wallet_ledger_entries_ai_credit_reservation_id",
        table_name="wallet_ledger_entries",
        schema="commerce",
    )
    op.drop_constraint(
        "fk_wallet_ledger_entries_ai_credit_reservation_id_ai_credit_reservations",
        "wallet_ledger_entries",
        schema="commerce",
        type_="foreignkey",
    )
    op.drop_column("wallet_ledger_entries", "ai_credit_reservation_id", schema="commerce")
    op.drop_constraint(
        "ck_ai_credit_reservations_unpaid_credits_nonnegative",
        "ai_credit_reservations",
        schema="commerce",
        type_="check",
    )
    op.drop_constraint(
        "ck_ai_credit_reservations_valid_status",
        "ai_credit_reservations",
        schema="commerce",
        type_="check",
    )
    op.drop_column("ai_credit_reservations", "included_period_end", schema="commerce")
    op.drop_column("ai_credit_reservations", "plan_key", schema="commerce")
    op.drop_column("ai_credit_reservations", "unpaid_credits", schema="commerce")
    op.drop_column("wallet_accounts", "billing_hold", schema="commerce")
    op.drop_column("plan_entitlements", "billing_enabled", schema="commerce")
