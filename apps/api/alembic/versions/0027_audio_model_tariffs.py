"""Add audio modality tariffs to model price versions.

Revision ID: 0027_audio_model_tariffs
Revises: 0026_nullable_model_token_rates
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0027_audio_model_tariffs"
down_revision: str | Sequence[str] | None = "0026_nullable_model_token_rates"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for column in (
        "audio_input_usd_per_million",
        "audio_input_credits_per_million",
        "audio_usd_per_minute",
        "audio_credits_per_minute",
    ):
        is_usd_rate = column.endswith("usd_per_million") or column.endswith("usd_per_minute")
        precision = 10 if is_usd_rate else 6
        op.add_column(
            "ai_model_price_versions",
            sa.Column(column, sa.Numeric(20, precision), nullable=True),
            schema="commerce",
        )
    op.create_check_constraint(
        "ck_ai_model_price_versions_audio_input_usd_nonnegative",
        "ai_model_price_versions",
        "audio_input_usd_per_million IS NULL OR audio_input_usd_per_million >= 0",
        schema="commerce",
    )
    op.create_check_constraint(
        "ck_ai_model_price_versions_audio_input_credits_nonnegative",
        "ai_model_price_versions",
        "audio_input_credits_per_million IS NULL OR audio_input_credits_per_million >= 0",
        schema="commerce",
    )
    op.create_check_constraint(
        "ck_ai_model_price_versions_audio_minute_usd_nonnegative",
        "ai_model_price_versions",
        "audio_usd_per_minute IS NULL OR audio_usd_per_minute >= 0",
        schema="commerce",
    )
    op.create_check_constraint(
        "ck_ai_model_price_versions_audio_minute_credits_nonnegative",
        "ai_model_price_versions",
        "audio_credits_per_minute IS NULL OR audio_credits_per_minute >= 0",
        schema="commerce",
    )


def downgrade() -> None:
    for constraint in (
        "ck_ai_model_price_versions_audio_minute_credits_nonnegative",
        "ck_ai_model_price_versions_audio_minute_usd_nonnegative",
        "ck_ai_model_price_versions_audio_input_credits_nonnegative",
        "ck_ai_model_price_versions_audio_input_usd_nonnegative",
    ):
        op.drop_constraint(
            constraint,
            "ai_model_price_versions",
            schema="commerce",
            type_="check",
        )
    for column in (
        "audio_credits_per_minute",
        "audio_usd_per_minute",
        "audio_input_credits_per_million",
        "audio_input_usd_per_million",
    ):
        op.drop_column("ai_model_price_versions", column, schema="commerce")
