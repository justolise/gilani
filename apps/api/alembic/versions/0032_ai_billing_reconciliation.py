"""Allow the billing reconciliation worker to discover expired reservations.

Revision ID: 0032_ai_billing_reconciliation
Revises: 0031_effective_payment_pricing
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0032_ai_billing_reconciliation"
down_revision: str | Sequence[str] | None = "0031_effective_payment_pricing"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_ai_credit_reservations_status_expires_at
        ON commerce.ai_credit_reservations (status, expires_at)
    """)
    op.execute("ALTER TABLE commerce.ai_credit_reservations ENABLE ROW LEVEL SECURITY")
    op.execute("""
        DROP POLICY IF EXISTS ai_credit_reservations_billing_reconciliation_read
        ON commerce.ai_credit_reservations
    """)
    op.execute("""
        CREATE POLICY ai_credit_reservations_billing_reconciliation_read
        ON commerce.ai_credit_reservations
        FOR SELECT
        USING (
            current_setting('app.service_context', true) = 'billing_reconciliation'
        )
    """)


def downgrade() -> None:
    op.execute("""
        DROP INDEX IF EXISTS commerce.ix_ai_credit_reservations_status_expires_at
    """)
    op.execute("""
        DROP POLICY IF EXISTS ai_credit_reservations_billing_reconciliation_read
        ON commerce.ai_credit_reservations
    """)
