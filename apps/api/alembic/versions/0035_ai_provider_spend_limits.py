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


def downgrade() -> None:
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
