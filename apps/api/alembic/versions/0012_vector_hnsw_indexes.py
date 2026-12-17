"""Add pgvector cosine HNSW indexes for private and published note chunks.

Revision ID: 0012_vector_hnsw_indexes
Revises: 0011_outbox_retry_schedule
Create Date: 2026-12-17
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0012_vector_hnsw_indexes"
down_revision: str | Sequence[str] | None = "0011_outbox_retry_schedule"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # HNSW is available in pgvector >= 0.5.0. Keep migrations compatible
    # with older installations; operators can upgrade the extension and rerun
    # the documented index creation if the extension is older.
    op.execute(
        """
        DO $$
        DECLARE
            installed_version text;
            extension_schema text;
        BEGIN
            SELECT e.extversion, n.nspname
            INTO installed_version, extension_schema
            FROM pg_extension e
            JOIN pg_namespace n ON n.oid = e.extnamespace
            WHERE e.extname = 'vector';

            IF installed_version IS NOT NULL
               AND string_to_array(installed_version, '.')::int[] >= ARRAY[0, 5, 0] THEN
                EXECUTE format(
                    'CREATE INDEX IF NOT EXISTS ix_note_chunks_embedding_hnsw '
                    'ON knowledge.note_chunks '
                    'USING hnsw (embedding %I.vector_cosine_ops) '
                    'WITH (m = 12, ef_construction = 64)',
                    extension_schema
                );

                EXECUTE format(
                    'CREATE INDEX IF NOT EXISTS ix_global_note_chunks_embedding_hnsw '
                    'ON knowledge.global_note_chunks '
                    'USING hnsw (embedding %I.vector_cosine_ops) '
                    'WITH (m = 12, ef_construction = 64)',
                    extension_schema
                );
            END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS knowledge.ix_global_note_chunks_embedding_hnsw")
    op.execute("DROP INDEX IF EXISTS knowledge.ix_note_chunks_embedding_hnsw")
