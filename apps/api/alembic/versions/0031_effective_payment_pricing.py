"""Add effective-dated M-Pesa plan and credit top-up pricing.

Revision ID: 0031_effective_payment_pricing
Revises: 0030_ai_policy_snapshot
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0031_effective_payment_pricing"
down_revision: str | Sequence[str] | None = "0030_ai_policy_snapshot"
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
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("payment_price_versions", schema="commerce"):
        op.create_table(
            "payment_price_versions",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("plan_key", sa.String(64), nullable=False),
            sa.Column("version", sa.Integer(), nullable=False),
            sa.Column("currency", sa.String(3), nullable=False, server_default="KES"),
            sa.Column("amount_kes", sa.Integer(), nullable=True),
            sa.Column("tokens_per_kes", sa.BigInteger(), nullable=True),
            sa.Column("minimum_amount_kes", sa.Integer(), nullable=True),
            sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
            sa.Column("effective_to", sa.DateTime(timezone=True), nullable=True),
            sa.Column("source_reference", sa.String(500), nullable=True),
            sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            ),
            sa.UniqueConstraint("plan_key", "version", name="uq_payment_price_version_plan"),
            sa.CheckConstraint(
                "version > 0", name="ck_payment_price_versions_version_positive"
            ),
            sa.CheckConstraint(
                "plan_key IN ('pro', 'topup')",
                name="ck_payment_price_versions_supported_plan",
            ),
            sa.CheckConstraint(
                "currency = 'KES'",
                name="ck_payment_price_versions_currency_kes",
            ),
            sa.CheckConstraint(
                "(plan_key = 'pro' AND amount_kes > 0 AND tokens_per_kes IS NULL "
                "AND minimum_amount_kes IS NULL) OR "
                "(plan_key = 'topup' AND amount_kes IS NULL AND tokens_per_kes > 0 "
                "AND minimum_amount_kes > 0)",
                name="ck_payment_price_versions_plan_price_shape",
            ),
            sa.CheckConstraint(
                "effective_to IS NULL OR effective_to > effective_from",
                name="ck_payment_price_versions_effective_range",
            ),
            schema="commerce",
        )

    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_payment_price_versions_plan_effective
        ON commerce.payment_price_versions (plan_key, effective_from, effective_to)
    """)
    op.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_payment_price_versions_current
        ON commerce.payment_price_versions (plan_key)
        WHERE effective_to IS NULL
    """)

    # Preserve the exact values already used by PaymentService before this migration.
    op.execute("""
        INSERT INTO commerce.payment_price_versions
            (id, plan_key, version, currency, amount_kes, tokens_per_kes,
             minimum_amount_kes, effective_from, source_reference)
        VALUES
            ('8c5e63c8-2fb1-4c79-9f0d-ec11b85d1a10', 'pro', 1, 'KES', 500,
             NULL, NULL, '2000-01-01T00:00:00+00:00',
             'legacy-code:PaymentService.PLAN_PRICES'),
            ('8c5e63c8-2fb1-4c79-9f0d-ec11b85d1a11', 'topup', 1, 'KES', NULL,
             1000, 10, '2000-01-01T00:00:00+00:00',
             'legacy-code:PaymentService.TOPUP_TOKENS_PER_KES')
        ON CONFLICT (plan_key, version) DO NOTHING
    """)

    payment_columns = {
        column["name"] for column in inspector.get_columns("payments", schema="commerce")
    }
    if "payment_price_version_id" not in payment_columns:
        op.add_column(
            "payments",
            sa.Column("payment_price_version_id", postgresql.UUID(as_uuid=True), nullable=True),
            schema="commerce",
        )
    if "topup_credits" not in payment_columns:
        op.add_column(
            "payments",
            sa.Column("topup_credits", sa.BigInteger(), nullable=False, server_default="0"),
            schema="commerce",
        )
    op.execute("""
        UPDATE commerce.payments AS payment
        SET payment_price_version_id = price.id,
            topup_credits = CASE
                WHEN payment.plan_key = 'topup' THEN payment.amount_kes::bigint * 1000
                ELSE 0
            END
        FROM commerce.payment_price_versions AS price
        WHERE payment.payment_price_version_id IS NULL
          AND price.plan_key = payment.plan_key
          AND price.effective_to IS NULL
    """)
    inspector = sa.inspect(bind)
    payment_foreign_keys = {
        foreign_key["name"]
        for foreign_key in inspector.get_foreign_keys("payments", schema="commerce")
    }
    if "fk_payments_payment_price_version" not in payment_foreign_keys:
        op.create_foreign_key(
            "fk_payments_payment_price_version",
            "payments",
            "payment_price_versions",
            ["payment_price_version_id"],
            ["id"],
            source_schema="commerce",
            referent_schema="commerce",
            ondelete="RESTRICT",
        )
    payment_checks = {
        check["name"]
        for check in inspector.get_check_constraints("payments", schema="commerce")
    }
    if "ck_payments_topup_credits_nonnegative" not in payment_checks:
        op.create_check_constraint(
            "ck_payments_topup_credits_nonnegative",
            "payments",
            "topup_credits >= 0",
            schema="commerce",
        )

    op.execute("ALTER TABLE commerce.payment_price_versions ENABLE ROW LEVEL SECURITY")
    op.execute(
        "DROP POLICY IF EXISTS payment_price_versions_runtime_read "
        "ON commerce.payment_price_versions"
    )
    op.execute(
        "DROP POLICY IF EXISTS payment_price_versions_admin_read "
        "ON commerce.payment_price_versions"
    )
    op.execute(
        "DROP POLICY IF EXISTS payment_price_versions_admin_write "
        "ON commerce.payment_price_versions"
    )
    op.execute("""
        CREATE POLICY payment_price_versions_runtime_read
        ON commerce.payment_price_versions
        FOR SELECT
        USING (
            effective_from <= now()
            AND (effective_to IS NULL OR effective_to > now())
        )
    """)
    op.execute(f"""
        CREATE POLICY payment_price_versions_admin_read
        ON commerce.payment_price_versions
        FOR SELECT
        USING ({_ADMIN_CHECK})
    """)
    op.execute(f"""
        CREATE POLICY payment_price_versions_admin_write
        ON commerce.payment_price_versions
        FOR ALL
        USING ({_ADMIN_CHECK})
        WITH CHECK ({_ADMIN_CHECK})
    """)
    op.execute("GRANT SELECT, INSERT, UPDATE ON commerce.payment_price_versions TO gilani_runtime")

    op.execute("""
        CREATE OR REPLACE FUNCTION commerce.protect_payment_price_history()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, commerce
        AS $function$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'Payment price history cannot be deleted'
                    USING ERRCODE = '42501';
            END IF;

            IF (to_jsonb(OLD) - 'effective_to') IS DISTINCT FROM
               (to_jsonb(NEW) - 'effective_to')
                OR OLD.effective_to IS NOT NULL
                OR NEW.effective_to IS NULL
                OR NEW.effective_to <= OLD.effective_from
            THEN
                RAISE EXCEPTION 'Payment price versions are immutable'
                    USING ERRCODE = '42501';
            END IF;
            RETURN NEW;
        END;
        $function$
    """)
    op.execute("""
        DROP TRIGGER IF EXISTS trg_protect_payment_price_history
        ON commerce.payment_price_versions
    """)
    op.execute("""
        CREATE TRIGGER trg_protect_payment_price_history
        BEFORE UPDATE OR DELETE ON commerce.payment_price_versions
        FOR EACH ROW EXECUTE FUNCTION commerce.protect_payment_price_history()
    """)


def downgrade() -> None:
    op.execute("""
        DROP TRIGGER IF EXISTS trg_protect_payment_price_history
        ON commerce.payment_price_versions
    """)
    op.execute("DROP FUNCTION IF EXISTS commerce.protect_payment_price_history()")
    op.drop_constraint(
        "ck_payments_topup_credits_nonnegative",
        "payments",
        schema="commerce",
        type_="check",
    )
    op.drop_constraint(
        "fk_payments_payment_price_version",
        "payments",
        schema="commerce",
        type_="foreignkey",
    )
    op.drop_column("payments", "topup_credits", schema="commerce")
    op.drop_column("payments", "payment_price_version_id", schema="commerce")
    op.execute(
        "DROP POLICY IF EXISTS payment_price_versions_admin_write "
        "ON commerce.payment_price_versions"
    )
    op.execute(
        "DROP POLICY IF EXISTS payment_price_versions_admin_read ON commerce.payment_price_versions"
    )
    op.execute(
        "DROP POLICY IF EXISTS payment_price_versions_runtime_read "
        "ON commerce.payment_price_versions"
    )
    op.drop_index(
        "uq_payment_price_versions_current",
        table_name="payment_price_versions",
        schema="commerce",
    )
    op.drop_index(
        "ix_payment_price_versions_plan_effective",
        table_name="payment_price_versions",
        schema="commerce",
    )
    op.drop_table("payment_price_versions", schema="commerce")
