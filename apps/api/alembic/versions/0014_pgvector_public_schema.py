"""Normalize pgvector extension schema for SQLAlchemy type resolution.

Revision ID: 0014_pgvector_public_schema
Revises: 0013_teacher_escalation_rls
Create Date: 2026-12-17
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0014_pgvector_public_schema"
down_revision: str | Sequence[str] | None = "0013_teacher_escalation_rls"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # SQLAlchemy emits the VECTOR type without a schema qualifier. Keeping
    # pgvector in public makes the type resolvable on ordinary PostgreSQL
    # connections and keeps operator-class references consistent.
    op.execute(
        """
        DO $$
        DECLARE
            extension_schema text;
        BEGIN
            SELECT namespace.nspname
            INTO extension_schema
            FROM pg_extension extension
            JOIN pg_namespace namespace ON namespace.oid = extension.extnamespace
            WHERE extension.extname = 'vector';

            IF extension_schema IS NULL THEN
                CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;
            ELSIF extension_schema <> 'public' THEN
                ALTER EXTENSION vector SET SCHEMA public;
            END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    # Do not move pgvector back into the extensions schema. Existing
    # application connections may rely on the public type resolution.
    pass
