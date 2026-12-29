"""Add database-managed monthly provider and global AI spend ceilings.

Revision ID: 0035_ai_provider_spend_limits
Revises: 0034_monthly_credit_cap
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0035_ai_provider_spend_limits"
down_revision: str | Sequence[str] | None = "0034_monthly_credit_cap"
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
    op.add_column(
        "ai_credit_reservations",
        sa.Column("provider_cost_reserved_usd", sa.Numeric(20, 10), nullable=True),
        schema="commerce",
    )
    op.add_column(
        "ai_credit_reservations",
        sa.Column(
            "provider_cost_provider_keys",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        schema="commerce",
    )
    op.execute(
        """
        UPDATE commerce.ai_credit_reservations
        SET provider_cost_reserved_usd = max_operation_cost_usd,
            provider_cost_provider_keys = '["gemini", "openai", "anthropic", "groq"]'::jsonb
        WHERE status IN ('reserved', 'needs_review')
          AND max_operation_cost_usd IS NOT NULL
        """
    )
    op.create_check_constraint(
        "ck_ai_credit_reservations_provider_cost_reserved_nonnegative",
        "ai_credit_reservations",
        "provider_cost_reserved_usd IS NULL OR provider_cost_reserved_usd >= 0",
        schema="commerce",
    )
    op.create_table(
        "ai_provider_spend_limits",
        sa.Column("provider_key", sa.String(40), primary_key=True),
        sa.Column("monthly_limit_usd", sa.Numeric(20, 10), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "provider_key IN ('*', 'gemini', 'openai', 'anthropic', 'groq')",
            name="ck_ai_provider_spend_limits_provider_key",
        ),
        sa.CheckConstraint(
            "monthly_limit_usd >= 0",
            name="ck_ai_provider_spend_limits_monthly_limit_nonnegative",
        ),
        schema="commerce",
    )

    op.execute(
        """
        INSERT INTO commerce.ai_provider_spend_limits (
            provider_key, monthly_limit_usd, enabled
        ) VALUES ('*', 0, false)
        ON CONFLICT (provider_key) DO NOTHING
        """
    )
    op.execute("ALTER TABLE commerce.ai_provider_spend_limits ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY ai_provider_spend_limits_admin_read "
        "ON commerce.ai_provider_spend_limits FOR SELECT USING (" + _ADMIN_CHECK + ")"
    )
    op.execute(
        "CREATE POLICY ai_provider_spend_limits_admin_insert "
        "ON commerce.ai_provider_spend_limits FOR INSERT WITH CHECK (" + _ADMIN_CHECK + ")"
    )
    op.execute(
        "CREATE POLICY ai_provider_spend_limits_admin_update "
        "ON commerce.ai_provider_spend_limits FOR UPDATE "
        "USING (" + _ADMIN_CHECK + ") WITH CHECK (" + _ADMIN_CHECK + ")"
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE ON commerce.ai_provider_spend_limits TO gilani_runtime"
    )

    op.execute("""
        CREATE OR REPLACE FUNCTION commerce.get_ai_provider_spend_limits()
        RETURNS TABLE (provider_key text, monthly_limit_usd numeric)
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = pg_catalog, commerce
        SET row_security = off
        AS $spend_limits$
            SELECT limits.provider_key, limits.monthly_limit_usd
            FROM commerce.ai_provider_spend_limits AS limits
            WHERE limits.enabled = true
        $spend_limits$
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION commerce.get_ai_provider_spend_totals(
            requested_provider_key text,
            period_start timestamptz,
            period_end timestamptz
        )
        RETURNS TABLE (
            actual_cost_usd numeric,
            reserved_cost_usd numeric,
            unbounded_reservation_count bigint
        )
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, commerce
        SET row_security = off
        AS $spend_limits$
        BEGIN
            IF requested_provider_key NOT IN ('*', 'gemini', 'openai', 'anthropic', 'groq') THEN
                RAISE EXCEPTION 'Unsupported AI provider spend key';
            END IF;
            RETURN QUERY
            SELECT
                COALESCE(SUM(events.provider_cost_usd), 0)::numeric,
                (
                    SELECT COALESCE(SUM(reservations.provider_cost_reserved_usd), 0)::numeric
                    FROM commerce.ai_credit_reservations AS reservations

                      WHERE reservations.status IN ('reserved', 'needs_review')
                      AND (
                          requested_provider_key = '*'
                          OR reservations.provider_cost_provider_keys ? requested_provider_key
                      )
                ),
                (
                    SELECT COUNT(*)::bigint
                    FROM commerce.ai_credit_reservations AS reservations

                      WHERE reservations.status IN ('reserved', 'needs_review')
                      AND reservations.provider_cost_reserved_usd IS NULL
                )
            FROM commerce.ai_usage_events AS events
            WHERE events.created_at >= period_start
              AND events.created_at < period_end
              AND events.provider_cost_usd IS NOT NULL
              AND (
                  requested_provider_key = '*'
                  OR events.provider_key = requested_provider_key
              );
        END;
        $spend_limits$
    """)

    op.execute("""
        CREATE OR REPLACE FUNCTION commerce.lock_ai_provider_spend_guard()
        RETURNS void
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, commerce
        SET row_security = off
        AS $spend_guard$
        BEGIN
            PERFORM 1
            FROM commerce.ai_provider_spend_limits
            WHERE provider_key = '*'
            FOR SHARE;
        END;
        $spend_guard$
    """)
    op.execute("REVOKE ALL ON FUNCTION commerce.get_ai_provider_spend_limits() FROM PUBLIC")
    op.execute("REVOKE ALL ON FUNCTION commerce.lock_ai_provider_spend_guard() FROM PUBLIC")
    op.execute(
        "REVOKE ALL ON FUNCTION commerce.get_ai_provider_spend_totals("
        "text, timestamptz, timestamptz) FROM PUBLIC"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION commerce.get_ai_provider_spend_limits() TO gilani_runtime"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION commerce.lock_ai_provider_spend_guard() TO gilani_runtime"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION commerce.get_ai_provider_spend_totals("
        "text, timestamptz, timestamptz) TO gilani_runtime"
    )


def downgrade() -> None:
    op.execute(
        "DROP FUNCTION IF EXISTS commerce.get_ai_provider_spend_totals("
        "text, timestamptz, timestamptz)"
    )
    op.execute("DROP FUNCTION IF EXISTS commerce.get_ai_provider_spend_limits()")
    op.execute("DROP FUNCTION IF EXISTS commerce.lock_ai_provider_spend_guard()")
    op.execute(
        "DROP POLICY IF EXISTS ai_provider_spend_limits_admin_update "
        "ON commerce.ai_provider_spend_limits"
    )
    op.execute(
        "DROP POLICY IF EXISTS ai_provider_spend_limits_admin_insert "
        "ON commerce.ai_provider_spend_limits"
    )
    op.execute(
        "DROP POLICY IF EXISTS ai_provider_spend_limits_admin_read "
        "ON commerce.ai_provider_spend_limits"
    )
    op.drop_table("ai_provider_spend_limits", schema="commerce")
    op.drop_constraint(
        "ck_ai_credit_reservations_provider_cost_reserved_nonnegative",
        "ai_credit_reservations",
        schema="commerce",
        type_="check",
    )
    op.drop_column(
        "ai_credit_reservations",
        "provider_cost_provider_keys",
        schema="commerce",
    )
    op.drop_column(
        "ai_credit_reservations",
        "provider_cost_reserved_usd",
        schema="commerce",
    )
