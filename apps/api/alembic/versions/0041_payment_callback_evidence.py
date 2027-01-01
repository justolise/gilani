"""Allow authenticated M-Pesa callbacks to persist immutable settlement evidence.

Revision ID: 0041_payment_callback_evidence
Revises: 0040_deletion_lifecycle_rls
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0041_payment_callback_evidence"
down_revision: str | Sequence[str] | None = "0040_deletion_lifecycle_rls"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_audit_logs_payment_callback_lookup
        ON audit.audit_logs (subject_id, action, created_at DESC)
        WHERE action = 'payment.provider_callback.verified'
        """
    )

    # AuditLog already provides durable append-only storage. Do not enable or
    # disable RLS here: preserve the live table's existing RLS state and add
    # narrowly scoped policies that apply if RLS is enabled.
    op.execute("DROP POLICY IF EXISTS audit_logs_payment_callback_access ON audit.audit_logs")
    op.execute(
        """
        CREATE POLICY audit_logs_payment_callback_access
        ON audit.audit_logs
        FOR ALL
        USING (current_setting('app.service_context', true) = 'payments_callback')
        WITH CHECK (current_setting('app.service_context', true) = 'payments_callback')
        """
    )
    op.execute("DROP POLICY IF EXISTS audit_logs_admin_payment_access ON audit.audit_logs")
    op.execute(
        """
        CREATE POLICY audit_logs_admin_payment_access
        ON audit.audit_logs
        FOR ALL
        USING (
            identity.is_active_administrator(
                NULLIF(current_setting('app.user_id', true), '')::uuid
            )
        )
        WITH CHECK (
            identity.is_active_administrator(
                NULLIF(current_setting('app.user_id', true), '')::uuid
            )
        )
        """
    )
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gilani_runtime') THEN
                GRANT USAGE ON SCHEMA audit TO gilani_runtime;
                GRANT SELECT, INSERT ON audit.audit_logs TO gilani_runtime;
                GRANT EXECUTE ON FUNCTION identity.is_active_administrator(uuid)
                    TO gilani_runtime;
            END IF;
        END;
        $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS audit.ix_audit_logs_payment_callback_lookup")
    op.execute("DROP POLICY IF EXISTS audit_logs_admin_payment_access ON audit.audit_logs")
    op.execute("DROP POLICY IF EXISTS audit_logs_payment_callback_access ON audit.audit_logs")
