"""Harden app.current_user_id search_path and lock down public.alembic_version RLS.

Revision ID: 0005_harden_rls_and_search_path
Revises: 0004_widen_profile_fields
Create Date: 2026-12-08
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0005_harden_rls_and_search_path"
down_revision: str | Sequence[str] | None = "0004_widen_profile_fields"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Fix mutable search_path on app.current_user_id()
    op.execute(
        """
        CREATE OR REPLACE FUNCTION app.current_user_id()
        RETURNS uuid
        LANGUAGE sql
        STABLE
        SET search_path = pg_catalog
        AS $$
            SELECT NULLIF(pg_catalog.current_setting('app.user_id', true), '')::uuid
        $$;
        """
    )

    # Lock down public.alembic_version from PostgREST anon/authenticated access
    op.execute(
        """
        DO $$
        BEGIN
            IF to_regclass('public.alembic_version') IS NOT NULL THEN
                ALTER TABLE public.alembic_version ENABLE ROW LEVEL SECURITY;
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                    EXECUTE 'REVOKE ALL ON TABLE public.alembic_version FROM anon';
                END IF;
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                    EXECUTE 'REVOKE ALL ON TABLE public.alembic_version FROM authenticated';
                END IF;
            END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION app.current_user_id()
        RETURNS uuid
        LANGUAGE sql
        STABLE
        AS $$
            SELECT NULLIF(current_setting('app.user_id', true), '')::uuid
        $$;
        """
    )
    op.execute(
        """
        DO $$
        BEGIN
            IF to_regclass('public.alembic_version') IS NOT NULL THEN
                ALTER TABLE public.alembic_version DISABLE ROW LEVEL SECURITY;
            END IF;
        END
        $$;
        """
    )
