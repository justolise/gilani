"""Snapshot the included-credit period start on each reservation.

Revision ID: 0028_ai_credit_period_start
Revises: 0027_audio_model_tariffs
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0028_ai_credit_period_start"
down_revision: str | Sequence[str] | None = "0027_audio_model_tariffs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "ai_credit_reservations",
        sa.Column("included_period_start", sa.Date(), nullable=True),
        schema="commerce",
    )
    op.create_check_constraint(
        "ck_ai_credit_reservations_valid_included_period",
        "ai_credit_reservations",
        "included_period_start IS NULL OR "
        "(included_period_end IS NOT NULL AND included_period_start < included_period_end)",
        schema="commerce",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_ai_credit_reservations_valid_included_period",
        "ai_credit_reservations",
        schema="commerce",
        type_="check",
    )
    op.drop_column(
        "ai_credit_reservations",
        "included_period_start",
        schema="commerce",
    )
