"""Store immutable provider invoice summaries for cost reconciliation.

Revision ID: 0033_ai_provider_invoice_reconciliation
Revises: 0032_ai_billing_reconciliation
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0033_ai_provider_invoice_reconciliation"
down_revision: str | Sequence[str] | None = "0032_ai_billing_reconciliation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ADMIN_CHECK = """
EXISTS (
    SELECT 1
    FROM identity.user_roles AS user_role
    WHERE user_role.user_id = app.current_user_id()
      AND user_role.role_key = 'admin'
      AND user_role.revoked_at IS NULL
)
"""


def upgrade() -> None:
    op.create_table(
        "ai_provider_invoices",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("provider_key", sa.String(40), nullable=False),
        sa.Column("invoice_reference", sa.String(160), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("total_reported_cost_usd", sa.Numeric(20, 10), nullable=False),
        sa.Column("line_count", sa.Integer(), nullable=False),
        sa.Column("source_reference", sa.String(500), nullable=True),
        sa.Column("imported_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "provider_key",
            "invoice_reference",
            name="uq_ai_provider_invoice_reference",
        ),
        sa.CheckConstraint(
            "period_end >= period_start",
            name="ck_ai_provider_invoices_valid_period",
        ),
        sa.CheckConstraint(
            "total_reported_cost_usd >= 0",
            name="ck_ai_provider_invoices_cost_nonnegative",
        ),
        sa.CheckConstraint(
            "line_count > 0",
            name="ck_ai_provider_invoices_line_count_positive",
        ),
        sa.CheckConstraint(
            "currency = 'USD'",
            name="ck_ai_provider_invoices_currency_usd",
        ),
        schema="commerce",
    )
    op.create_index(
        "ix_ai_provider_invoices_provider_period",
        "ai_provider_invoices",
        ["provider_key", "period_start", "period_end"],
        schema="commerce",
    )

    op.create_table(
        "ai_provider_invoice_lines",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "invoice_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("commerce.ai_provider_invoices.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("model_key", sa.String(160), nullable=False),
        sa.Column("line_reference", sa.String(160), nullable=True),
        sa.Column("reported_cost_usd", sa.Numeric(20, 10), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "invoice_id",
            "model_key",
            name="uq_ai_provider_invoice_line_model",
        ),
        sa.CheckConstraint(
            "reported_cost_usd >= 0",
            name="ck_ai_provider_invoice_lines_cost_nonnegative",
        ),
        schema="commerce",
    )
    op.create_index(
        "ix_ai_provider_invoice_lines_invoice",
        "ai_provider_invoice_lines",
        ["invoice_id"],
        schema="commerce",
    )

    for table in ("ai_provider_invoices", "ai_provider_invoice_lines"):
        op.execute(f"ALTER TABLE commerce.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY {table}_admin_read
            ON commerce.{table}
            FOR SELECT USING ({_ADMIN_CHECK})
        """)
        op.execute(f"""
            CREATE POLICY {table}_admin_insert
            ON commerce.{table}
            FOR INSERT WITH CHECK ({_ADMIN_CHECK})
        """)
        op.execute(f"GRANT SELECT, INSERT ON commerce.{table} TO gilani_runtime")

    op.execute("""
        CREATE OR REPLACE FUNCTION commerce.prevent_ai_provider_invoice_mutation()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, commerce
        AS $$
        BEGIN
            RAISE EXCEPTION 'Provider invoice records are immutable';
        END;
        $$
    """)
    for table in ("ai_provider_invoices", "ai_provider_invoice_lines"):
        op.execute(f"""
            CREATE TRIGGER trg_{table}_immutable
            BEFORE UPDATE OR DELETE ON commerce.{table}
            FOR EACH ROW
            EXECUTE FUNCTION commerce.prevent_ai_provider_invoice_mutation()
        """)


def downgrade() -> None:
    for table in ("ai_provider_invoice_lines", "ai_provider_invoices"):
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_immutable ON commerce.{table}")
    op.execute("DROP FUNCTION IF EXISTS commerce.prevent_ai_provider_invoice_mutation()")
    for table in ("ai_provider_invoice_lines", "ai_provider_invoices"):
        op.execute(f"DROP POLICY IF EXISTS {table}_admin_insert ON commerce.{table}")
        op.execute(f"DROP POLICY IF EXISTS {table}_admin_read ON commerce.{table}")
    op.drop_table("ai_provider_invoice_lines", schema="commerce")
    op.drop_table("ai_provider_invoices", schema="commerce")
