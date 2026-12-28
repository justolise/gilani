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
    op.execute(
        """
        DO $
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'commerce'
                  AND table_name = 'wallet_accounts'
                  AND column_name = 'billing_hold'
            ) THEN
                ALTER TABLE commerce.wallet_accounts
                ADD COLUMN billing_hold boolean NOT NULL DEFAULT false;
            END IF;
        END $;
        """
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
    op.execute(
        """
        DO $
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'commerce'
                  AND table_name = 'wallet_ledger_entries'
                  AND column_name = 'ai_credit_reservation_id'
            ) THEN
                ALTER TABLE commerce.wallet_ledger_entries
                ADD COLUMN ai_credit_reservation_id uuid;
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname =
                    'fk_wallet_ledger_entries_ai_credit_reservation_id_ai_credit_reservations'
            ) THEN
                ALTER TABLE commerce.wallet_ledger_entries
                ADD CONSTRAINT
                    fk_wallet_ledger_entries_ai_credit_reservation_id_ai_credit_reservations
                FOREIGN KEY (ai_credit_reservation_id)
                REFERENCES commerce.ai_credit_reservations(id)
                ON DELETE RESTRICT;
            END IF;
        END $;
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_wallet_ledger_entries_ai_credit_reservation_id
        ON commerce.wallet_ledger_entries (ai_credit_reservation_id);
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP INDEX IF EXISTS commerce.ix_wallet_ledger_entries_ai_credit_reservation_id;
        ALTER TABLE commerce.wallet_ledger_entries
        DROP CONSTRAINT IF EXISTS
            fk_wallet_ledger_entries_ai_credit_reservation_id_ai_credit_reservations;
        ALTER TABLE commerce.wallet_ledger_entries
        DROP COLUMN IF EXISTS ai_credit_reservation_id;
        """
    )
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
    op.execute(
        "ALTER TABLE commerce.wallet_accounts DROP COLUMN IF EXISTS billing_hold;"
    )
    op.drop_column("plan_entitlements", "billing_enabled", schema="commerce")
