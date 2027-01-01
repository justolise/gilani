"""Snapshot task routing policy limits on each AI credit reservation.

Revision ID: 0030_ai_policy_snapshot
Revises: 0029_ai_task_route
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0030_ai_policy_snapshot"
down_revision: str | Sequence[str] | None = "0029_ai_task_route"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "ai_credit_reservations",
        sa.Column("task_type", sa.String(64), nullable=True),
        schema="commerce",
    )
    op.add_column(
        "ai_credit_reservations",
        sa.Column("routing_policy_version", sa.String(64), nullable=True),
        schema="commerce",
    )
    op.add_column(
        "ai_credit_reservations",
        sa.Column("max_operation_cost_usd", sa.Numeric(20, 10), nullable=True),
        schema="commerce",
    )
    op.add_column(
        "ai_credit_reservations",
        sa.Column("max_operation_credits", sa.BigInteger(), nullable=True),
        schema="commerce",
    )
    op.add_column(
        "ai_credit_reservations",
        sa.Column("max_input_tokens", sa.Integer(), nullable=True),
        schema="commerce",
    )
    op.add_column(
        "ai_credit_reservations",
        sa.Column("max_output_tokens", sa.Integer(), nullable=True),
        schema="commerce",
    )
    op.create_check_constraint(
        "max_operation_cost_nonnegative",
        "ai_credit_reservations",
        "max_operation_cost_usd IS NULL OR max_operation_cost_usd >= 0",
        schema="commerce",
    )
    op.create_check_constraint(
        "max_operation_credits_nonnegative",
        "ai_credit_reservations",
        "max_operation_credits IS NULL OR max_operation_credits >= 0",
        schema="commerce",
    )
    op.create_check_constraint(
        "max_input_tokens_positive",
        "ai_credit_reservations",
        "max_input_tokens IS NULL OR max_input_tokens > 0",
        schema="commerce",
    )
    op.create_check_constraint(
        "max_output_tokens_positive",
        "ai_credit_reservations",
        "max_output_tokens IS NULL OR max_output_tokens > 0",
        schema="commerce",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_ai_credit_reservations_max_output_tokens_positive",
        "ai_credit_reservations",
        schema="commerce",
        type_="check",
    )
    op.drop_constraint(
        "ck_ai_credit_reservations_max_input_tokens_positive",
        "ai_credit_reservations",
        schema="commerce",
        type_="check",
    )
    op.drop_constraint(
        "ck_ai_credit_reservations_max_operation_credits_nonnegative",
        "ai_credit_reservations",
        schema="commerce",
        type_="check",
    )
    op.drop_constraint(
        "ck_ai_credit_reservations_max_operation_cost_nonnegative",
        "ai_credit_reservations",
        schema="commerce",
        type_="check",
    )
    for column_name in (
        "max_output_tokens",
        "max_input_tokens",
        "max_operation_credits",
        "max_operation_cost_usd",
        "routing_policy_version",
        "task_type",
    ):
        op.drop_column("ai_credit_reservations", column_name, schema="commerce")
