"""Add identity.user_settings table for permanent per-user settings storage.

Revision ID: 0002_add_user_settings_table
Revises: 0001_portable_baseline
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_add_user_settings_table"
down_revision: str | Sequence[str] | None = "0001_portable_baseline"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    if not insp.has_table("user_settings", schema="identity"):
        op.create_table(
            "user_settings",
            sa.Column(
                "user_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("identity.users.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            # Locale
            sa.Column("language", sa.String(10), nullable=False, server_default="en"),
            sa.Column("date_format", sa.String(20), nullable=False, server_default="YYYY-MM-DD"),
            sa.Column(
                "time_zone",
                sa.String(64),
                nullable=False,
                server_default="Africa/Nairobi",
            ),
            # Pedagogical
            sa.Column("tutor_tone", sa.String(50), nullable=False, server_default="encouraging"),
            sa.Column("tutor_style", sa.String(50), nullable=False, server_default="socratic"),
            sa.Column("tutor_depth", sa.String(50), nullable=False, server_default="standard"),
            sa.Column(
                "latex_auto_render",
                sa.Boolean,
                nullable=False,
                server_default="true",
            ),
            sa.Column(
                "code_execution_enabled",
                sa.Boolean,
                nullable=False,
                server_default="true",
            ),
            # Consent
            sa.Column(
                "disclaimer_accepted",
                sa.Boolean,
                nullable=False,
                server_default="false",
            ),
            sa.Column(
                "cookie_consent",
                sa.Boolean,
                nullable=False,
                server_default="false",
            ),
            sa.Column(
                "cookie_categories",
                postgresql.JSONB(astext_type=sa.Text()),
                nullable=False,
                server_default='["necessary"]',
            ),
            sa.Column(
                "analytics_consent",
                sa.Boolean,
                nullable=False,
                server_default="false",
            ),
            # Profile
            sa.Column("avatar_url", sa.String(1024), nullable=True),
            # Role-specific blobs
            sa.Column(
                "teacher_settings",
                postgresql.JSONB(astext_type=sa.Text()),
                nullable=False,
                server_default="{}",
            ),
            sa.Column(
                "admin_settings",
                postgresql.JSONB(astext_type=sa.Text()),
                nullable=False,
                server_default="{}",
            ),
            sa.Column(
                "custom_preferences",
                postgresql.JSONB(astext_type=sa.Text()),
                nullable=False,
                server_default="{}",
            ),
            # Timestamps (TimestampMixin)
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("now()"),
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("now()"),
                onupdate=sa.text("now()"),
            ),
            schema="identity",
        )

    existing_indexes = {idx["name"] for idx in insp.get_indexes("user_settings", schema="identity")}
    if "ix_identity_user_settings_user_id" not in existing_indexes:
        op.create_index(
            "ix_identity_user_settings_user_id",
            "user_settings",
            ["user_id"],
            schema="identity",
        )


def downgrade() -> None:
    op.drop_index(
        "ix_identity_user_settings_user_id",
        table_name="user_settings",
        schema="identity",
    )
    op.drop_table("user_settings", schema="identity")
