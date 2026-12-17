"""Allow scoped teacher access to assigned escalation conversations.

Revision ID: 0013_teacher_escalation_rls
Revises: 0012_vector_hnsw_indexes
Create Date: 2026-12-17
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0013_teacher_escalation_rls"
down_revision: str | Sequence[str] | None = "0012_vector_hnsw_indexes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Teacher access is limited to open/unassigned queue items or items already
    # assigned to that teacher. Admins use the same explicit role predicate.
    op.execute(
        """
        CREATE POLICY teacher_escalation_select
        ON learning.escalations
        FOR SELECT
        USING (
            EXISTS (
                SELECT 1 FROM identity.user_roles ur
                WHERE ur.user_id = app.current_user_id()
                  AND (
                      ur.role_key = 'admin'
                      OR (
                          ur.role_key = 'teacher'
                          AND (reviewer_id IS NULL OR reviewer_id = app.current_user_id())
                      )
                  )
                  AND ur.revoked_at IS NULL
            )
        );

        CREATE POLICY teacher_escalation_update
        ON learning.escalations
        FOR UPDATE
        USING (
            EXISTS (
                SELECT 1 FROM identity.user_roles ur
                WHERE ur.user_id = app.current_user_id()
                  AND (
                      ur.role_key = 'admin'
                      OR (ur.role_key = 'teacher' AND
                          (reviewer_id IS NULL OR reviewer_id = app.current_user_id()))
                  )
                  AND ur.revoked_at IS NULL
            )
        )
        WITH CHECK (
            EXISTS (
                SELECT 1 FROM identity.user_roles ur
                WHERE ur.user_id = app.current_user_id()
                  AND (
                      ur.role_key = 'admin'
                      OR (ur.role_key = 'teacher' AND reviewer_id = app.current_user_id())
                  )
                  AND ur.revoked_at IS NULL
            )
        );

        CREATE POLICY teacher_escalation_conversation_read
        ON learning.conversations
        FOR SELECT
        USING (
            EXISTS (
                SELECT 1
                FROM learning.escalations e
                JOIN identity.user_roles ur
                  ON ur.user_id = app.current_user_id()
                 AND ur.role_key IN ('teacher', 'admin')
                 AND ur.revoked_at IS NULL
                WHERE e.conversation_id = conversations.id
                  AND (
                      ur.role_key = 'admin'
                      OR e.reviewer_id IS NULL
                      OR e.reviewer_id = app.current_user_id()
                  )
                  AND e.status IN ('open', 'in_review', 'resolved', 'closed')
            )
        );

        CREATE POLICY teacher_escalation_message_read
        ON learning.messages
        FOR SELECT
        USING (
            EXISTS (
                SELECT 1
                FROM learning.escalations e
                JOIN identity.user_roles ur
                  ON ur.user_id = app.current_user_id()
                 AND ur.role_key IN ('teacher', 'admin')
                 AND ur.revoked_at IS NULL
                WHERE e.conversation_id = messages.conversation_id
                  AND e.user_id = messages.user_id
                  AND (
                      ur.role_key = 'admin'
                      OR e.reviewer_id IS NULL
                      OR e.reviewer_id = app.current_user_id()
                  )
                  AND e.status IN ('open', 'in_review', 'resolved', 'closed')
            )
        );

        CREATE POLICY teacher_escalation_message_insert
        ON learning.messages
        FOR INSERT
        WITH CHECK (
            role = 'assistant'
            AND EXISTS (
                SELECT 1
                FROM learning.escalations e
                JOIN identity.user_roles ur
                  ON ur.user_id = app.current_user_id()
                 AND ur.role_key IN ('teacher', 'admin')
                 AND ur.revoked_at IS NULL
                WHERE e.conversation_id = messages.conversation_id
                  AND e.user_id = messages.user_id
                  AND (ur.role_key = 'admin' OR e.reviewer_id = app.current_user_id())
                  AND e.status = 'resolved'
            )
        );

        CREATE POLICY teacher_escalation_notification_insert
        ON communications.notifications
        FOR INSERT
        WITH CHECK (
            type = 'escalation'
            AND EXISTS (
                SELECT 1
                FROM learning.escalations e
                JOIN identity.user_roles ur
                  ON ur.user_id = app.current_user_id()
                 AND ur.role_key IN ('teacher', 'admin')
                 AND ur.revoked_at IS NULL
                WHERE e.user_id = notifications.user_id
                  AND (ur.role_key = 'admin' OR e.reviewer_id = app.current_user_id())
                  AND e.status = 'resolved'
            )
        );
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP POLICY IF EXISTS teacher_escalation_notification_insert
            ON communications.notifications;
        DROP POLICY IF EXISTS teacher_escalation_message_insert
            ON learning.messages;
        DROP POLICY IF EXISTS teacher_escalation_message_read
            ON learning.messages;
        DROP POLICY IF EXISTS teacher_escalation_conversation_read
            ON learning.conversations;
        DROP POLICY IF EXISTS teacher_escalation_update
            ON learning.escalations;
        DROP POLICY IF EXISTS teacher_escalation_select
            ON learning.escalations;
        """
    )
