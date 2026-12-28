"""Restrict notification inserts to explicit trusted workflows.

Revision ID: 0028_notification_insert_scope
Revises: 0027_teacher_profile_scope
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0028_notification_insert_scope"
down_revision: str | Sequence[str] | None = "0027_teacher_profile_scope"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # The baseline owner-isolation policy is FOR ALL. PostgreSQL combines
    # permissive policies with OR, so it currently lets a user bypass the
    # workflow-specific INSERT policies by inserting a notification for
    # themselves. Keep owner access for inbox reads and read-state changes,
    # but require a dedicated policy for every notification insert.
    op.execute(
        """
        DROP POLICY IF EXISTS notifications_owner_isolation
            ON communications.notifications;

        CREATE POLICY notifications_owner_select
        ON communications.notifications
        FOR SELECT
        USING (user_id = app.current_user_id());

        CREATE POLICY notifications_owner_update
        ON communications.notifications
        FOR UPDATE
        USING (user_id = app.current_user_id())
        WITH CHECK (user_id = app.current_user_id());

        CREATE POLICY notifications_owner_delete
        ON communications.notifications
        FOR DELETE
        USING (user_id = app.current_user_id());

        CREATE POLICY contact_notification_insert
        ON communications.notifications
        FOR INSERT
        WITH CHECK (
            type = 'contact'
            AND current_setting('app.service_context', true) = 'contact_form'
            AND EXISTS (
                SELECT 1
                FROM identity.users AS recipient
                JOIN identity.user_roles AS recipient_role
                  ON recipient_role.user_id = recipient.id
                 AND recipient_role.role_key = 'admin'
                 AND recipient_role.revoked_at IS NULL
                WHERE recipient.id = notifications.user_id
                  AND recipient.status = 'active'
            )
        );
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP POLICY IF EXISTS contact_notification_insert
            ON communications.notifications;
        DROP POLICY IF EXISTS notifications_owner_select
            ON communications.notifications;
        DROP POLICY IF EXISTS notifications_owner_update
            ON communications.notifications;
        DROP POLICY IF EXISTS notifications_owner_delete
            ON communications.notifications;

        CREATE POLICY notifications_owner_isolation
        ON communications.notifications
        FOR ALL
        USING (user_id = app.current_user_id())
        WITH CHECK (user_id = app.current_user_id());
        """
    )
