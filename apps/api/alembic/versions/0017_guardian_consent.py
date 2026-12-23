"""Create auditable guardian consent records for minor learner accounts.

Revision ID: 0017_guardian_consent
Revises: 0016_security_rls_context
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0017_guardian_consent"
down_revision: str | Sequence[str] | None = "0016_security_rls_context"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "guardian_consents",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("child_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("guardian_email", sa.String(length=320), nullable=False),
        sa.Column("guardian_name", sa.String(length=120), nullable=True),
        sa.Column("relationship", sa.String(length=40), nullable=True),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("policy_version", sa.String(length=32), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["child_user_id"],
            ["identity.users.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
        schema="identity",
    )
    op.create_index(
        "ix_identity_guardian_consents_child_user_id",
        "guardian_consents",
        ["child_user_id"],
        schema="identity",
    )
    op.execute("ALTER TABLE identity.guardian_consents ENABLE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY guardian_consent_owner_and_token_access
        ON identity.guardian_consents
        FOR ALL
        USING (
            child_user_id = app.current_user_id()
            OR current_setting('app.service_context', true) = 'guardian_consent'
        )
        WITH CHECK (
            child_user_id = app.current_user_id()
            OR current_setting('app.service_context', true) = 'guardian_consent'
        )
        """
    )
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gilani_runtime') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE
                ON identity.guardian_consents TO gilani_runtime;
            END IF;
        END;
        $$;
        """
    )


def downgrade() -> None:
    op.execute(
        "DROP POLICY IF EXISTS guardian_consent_owner_and_token_access "
        "ON identity.guardian_consents"
    )
    op.drop_index(
        "ix_identity_guardian_consents_child_user_id",
        table_name="guardian_consents",
        schema="identity",
    )
    op.drop_table("guardian_consents", schema="identity")
