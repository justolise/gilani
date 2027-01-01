"""Tighten communications RLS policies to exclude PUBLIC and remove literal true checks.

Revision ID: 0046_tighten_comms_rls
Revises: 0045_secdef_identity_prov
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0046_tighten_comms_rls"
down_revision: str | Sequence[str] | None = "0045_secdef_identity_prov"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. communications.contact_messages: allow INSERT only via backend runtime role
    #    (prevents direct PostgREST anon/authenticated inserts and removes WITH CHECK (true)).
    op.execute(
        """
        DROP POLICY IF EXISTS contact_messages_public_insert ON communications.contact_messages;
        CREATE POLICY contact_messages_public_insert ON communications.contact_messages
        FOR INSERT
        WITH CHECK (pg_has_role(current_user, 'gilani_runtime', 'MEMBER'));
        """
    )

    # 2. communications.newsletter_subscribers: restrict runtime access to backend
    #    runtime and outbox worker roles (account deletion worker has its own policy).
    op.execute(
        """
        DROP POLICY IF EXISTS newsletter_subscribers_runtime_access
            ON communications.newsletter_subscribers;
        CREATE POLICY newsletter_subscribers_runtime_access
            ON communications.newsletter_subscribers
        FOR ALL
        USING (
            pg_has_role(current_user, 'gilani_runtime', 'MEMBER')
            OR pg_has_role(current_user, 'gilani_outbox_worker', 'MEMBER')
        )
        WITH CHECK (
            pg_has_role(current_user, 'gilani_runtime', 'MEMBER')
            OR pg_has_role(current_user, 'gilani_outbox_worker', 'MEMBER')
        );
        """
    )

    # 3. communications.notification_logs: keep owner/admin/outbox read+update+delete
    #    scope, and restrict INSERT to backend runtime or outbox worker roles.
    op.execute(
        """
        DROP POLICY IF EXISTS notification_logs_runtime_access ON communications.notification_logs;
        DROP POLICY IF EXISTS notification_logs_runtime_select ON communications.notification_logs;
        DROP POLICY IF EXISTS notification_logs_runtime_insert ON communications.notification_logs;
        DROP POLICY IF EXISTS notification_logs_runtime_update ON communications.notification_logs;
        DROP POLICY IF EXISTS notification_logs_runtime_delete ON communications.notification_logs;

        CREATE POLICY notification_logs_runtime_select ON communications.notification_logs
        FOR SELECT
        USING (
            user_id = app.current_user_id()
            OR identity.is_active_administrator(app.current_user_id())
            OR pg_has_role(current_user, 'gilani_outbox_worker', 'MEMBER')
        );

        CREATE POLICY notification_logs_runtime_insert ON communications.notification_logs
        FOR INSERT
        WITH CHECK (
            pg_has_role(current_user, 'gilani_runtime', 'MEMBER')
            OR pg_has_role(current_user, 'gilani_outbox_worker', 'MEMBER')
        );

        CREATE POLICY notification_logs_runtime_update ON communications.notification_logs
        FOR UPDATE
        USING (
            user_id = app.current_user_id()
            OR identity.is_active_administrator(app.current_user_id())
            OR pg_has_role(current_user, 'gilani_outbox_worker', 'MEMBER')
        )
        WITH CHECK (
            user_id = app.current_user_id()
            OR identity.is_active_administrator(app.current_user_id())
            OR pg_has_role(current_user, 'gilani_outbox_worker', 'MEMBER')
        );

        CREATE POLICY notification_logs_runtime_delete ON communications.notification_logs
        FOR DELETE
        USING (
            user_id = app.current_user_id()
            OR identity.is_active_administrator(app.current_user_id())
            OR pg_has_role(current_user, 'gilani_outbox_worker', 'MEMBER')
        );
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP POLICY IF EXISTS notification_logs_runtime_select ON communications.notification_logs;
        DROP POLICY IF EXISTS notification_logs_runtime_insert ON communications.notification_logs;
        DROP POLICY IF EXISTS notification_logs_runtime_update ON communications.notification_logs;
        DROP POLICY IF EXISTS notification_logs_runtime_delete ON communications.notification_logs;
        CREATE POLICY notification_logs_runtime_access ON communications.notification_logs
        FOR ALL
        USING (
            user_id = app.current_user_id()
            OR identity.is_active_administrator(app.current_user_id())
            OR pg_has_role(current_user, 'gilani_outbox_worker', 'MEMBER')
        )
        WITH CHECK (true);

        DROP POLICY IF EXISTS newsletter_subscribers_runtime_access
            ON communications.newsletter_subscribers;
        CREATE POLICY newsletter_subscribers_runtime_access
            ON communications.newsletter_subscribers
        FOR ALL
        USING (true)
        WITH CHECK (true);

        DROP POLICY IF EXISTS contact_messages_public_insert ON communications.contact_messages;
        CREATE POLICY contact_messages_public_insert ON communications.contact_messages
        FOR INSERT
        WITH CHECK (true);
        """
    )
