"""Widen curriculum and grade_level on identity.user_profiles to 120 chars.

Revision ID: 0004_widen_profile_fields
Revises: 0003_notifications_type_link
Create Date: 2026-12-06
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_widen_profile_fields"
down_revision: str | Sequence[str] | None = "0003_notifications_type_link"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "user_profiles",
        "curriculum",
        existing_type=sa.String(32),
        type_=sa.String(120),
        existing_nullable=True,
        schema="identity",
    )
    op.alter_column(
        "user_profiles",
        "grade_level",
        existing_type=sa.String(32),
        type_=sa.String(120),
        existing_nullable=True,
        schema="identity",
    )


def downgrade() -> None:
    op.alter_column(
        "user_profiles",
        "grade_level",
        existing_type=sa.String(120),
        type_=sa.String(32),
        existing_nullable=True,
        schema="identity",
    )
    op.alter_column(
        "user_profiles",
        "curriculum",
        existing_type=sa.String(120),
        type_=sa.String(32),
        existing_nullable=True,
        schema="identity",
    )
