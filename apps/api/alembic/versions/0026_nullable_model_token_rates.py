"""Allow omitted model rates to inherit their standard token tariff.

Revision ID: 0026_nullable_model_token_rates
Revises: 0025_exact_ai_credit_quotes
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0026_nullable_model_token_rates"
down_revision: str | Sequence[str] | None = "0025_exact_ai_credit_quotes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for column in (
        "cached_input_usd_per_million",
        "reasoning_usd_per_million",
        "cache_write_usd_per_million",
    ):
        op.alter_column(
            "ai_model_price_versions",
            column,
            schema="commerce",
            existing_type=sa.Numeric(20, 10),
            nullable=True,
            server_default=None,
        )


def downgrade() -> None:
    for column in (
        "cached_input_usd_per_million",
        "reasoning_usd_per_million",
        "cache_write_usd_per_million",
    ):
        op.execute(
            f"UPDATE commerce.ai_model_price_versions SET {column} = 0 WHERE {column} IS NULL"
        )
        op.alter_column(
            "ai_model_price_versions",
            column,
            schema="commerce",
            existing_type=sa.Numeric(20, 10),
            nullable=False,
            server_default="0",
        )
