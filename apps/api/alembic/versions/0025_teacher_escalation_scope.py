"""Restrict teacher escalation RLS to assigned, currently authorized reviewers.

Revision ID: 0025_teacher_escalation_scope
Revises: 0024_teacher_review_scope
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0025_teacher_escalation_scope"
down_revision: str | Sequence[str] | None = "0024_teacher_review_scope"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION identity.is_active_administrator(p_user_id uuid)
        RETURNS boolean
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, identity
        SET row_security = off
        AS $function$
            SELECT EXISTS (
                SELECT 1
                FROM identity.users AS administrator
                JOIN identity.user_roles AS admin_role
                  ON admin_role.user_id = administrator.id
                 AND admin_role.role_key = 'admin'
                 AND admin_role.revoked_at IS NULL
                WHERE administrator.id = p_user_id
                  AND administrator.status = 'active'
                  AND administrator.email_verified_at IS NOT NULL
            );
        $function$;
        REVOKE ALL ON FUNCTION identity.is_active_administrator(uuid) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION identity.is_active_administrator(uuid) TO gilani_runtime;

        DROP POLICY IF EXISTS student_escalation_select ON learning.escalations;
        CREATE POLICY student_escalation_select
        ON learning.escalations
        FOR SELECT
        USING (
            user_id = app.current_user_id()
            AND EXISTS (
                SELECT 1
                FROM identity.user_roles AS student_role
                WHERE student_role.user_id = app.current_user_id()
                  AND student_role.role_key = 'student'
                  AND student_role.revoked_at IS NULL
            )
        );

        DROP POLICY IF EXISTS teacher_escalation_select ON learning.escalations;
        CREATE POLICY teacher_escalation_select
        ON learning.escalations
        FOR SELECT
        USING (
            EXISTS (
                SELECT 1
                FROM identity.user_roles AS reviewer_role
                WHERE reviewer_role.user_id = app.current_user_id()
                  AND reviewer_role.revoked_at IS NULL
                  AND (
                      reviewer_role.role_key = 'admin'
                      OR (
                          reviewer_role.role_key = 'teacher'
                          AND reviewer_id = app.current_user_id()
                      )
                  )
            )
            AND identity.teacher_can_review_student(
                app.current_user_id(), user_id
            )
        );

        DROP POLICY IF EXISTS teacher_escalation_update ON learning.escalations;
        CREATE POLICY teacher_escalation_update
        ON learning.escalations
        FOR UPDATE
        USING (
            EXISTS (
                SELECT 1
                FROM identity.user_roles AS reviewer_role
                WHERE reviewer_role.user_id = app.current_user_id()
                  AND reviewer_role.revoked_at IS NULL
                  AND (
                      reviewer_role.role_key = 'admin'
                      OR (
                          reviewer_role.role_key = 'teacher'
                          AND reviewer_id = app.current_user_id()
                      )
                  )
            )
            AND identity.teacher_can_review_student(
                app.current_user_id(), user_id
            )
        )
        WITH CHECK (
            EXISTS (
                SELECT 1
                FROM identity.user_roles AS reviewer_role
                WHERE reviewer_role.user_id = app.current_user_id()
                  AND reviewer_role.revoked_at IS NULL
                  AND (
                      reviewer_role.role_key = 'admin'
                      OR (
                          reviewer_role.role_key = 'teacher'
                          AND reviewer_id = app.current_user_id()
                      )
                  )
            )
            AND identity.teacher_can_review_student(
                app.current_user_id(), user_id
            )
        );

        DROP POLICY IF EXISTS teacher_escalation_conversation_read
            ON learning.conversations;
        CREATE POLICY teacher_escalation_conversation_read
        ON learning.conversations
        FOR SELECT
        USING (
            EXISTS (
                SELECT 1
                FROM learning.escalations AS escalation
                JOIN identity.user_roles AS reviewer_role
                  ON reviewer_role.user_id = app.current_user_id()
                 AND reviewer_role.revoked_at IS NULL
                WHERE escalation.conversation_id = conversations.id
                  AND escalation.status IN ('open', 'in_review', 'resolved', 'closed')
                  AND (
                      reviewer_role.role_key = 'admin'
                      OR (
                          reviewer_role.role_key = 'teacher'
                          AND escalation.reviewer_id = app.current_user_id()
                      )
                  )
                  AND identity.teacher_can_review_student(
                      app.current_user_id(), escalation.user_id
                  )
            )
        );

        DROP POLICY IF EXISTS teacher_escalation_message_read ON learning.messages;
        CREATE POLICY teacher_escalation_message_read
        ON learning.messages
        FOR SELECT
        USING (
            EXISTS (
                SELECT 1
                FROM learning.escalations AS escalation
                JOIN identity.user_roles AS reviewer_role
                  ON reviewer_role.user_id = app.current_user_id()
                 AND reviewer_role.revoked_at IS NULL
                WHERE escalation.conversation_id = messages.conversation_id
                  AND escalation.user_id = messages.user_id
                  AND escalation.status IN ('open', 'in_review', 'resolved', 'closed')
                  AND (
                      reviewer_role.role_key = 'admin'
                      OR (
                          reviewer_role.role_key = 'teacher'
                          AND escalation.reviewer_id = app.current_user_id()
                      )
                  )
                  AND identity.teacher_can_review_student(
                      app.current_user_id(), escalation.user_id
                  )
            )
        );

        DROP POLICY IF EXISTS teacher_escalation_message_insert ON learning.messages;
        CREATE POLICY teacher_escalation_message_insert
        ON learning.messages
        FOR INSERT
        WITH CHECK (
            role = 'assistant'
            AND EXISTS (
                SELECT 1
                FROM learning.escalations AS escalation
                JOIN identity.user_roles AS reviewer_role
                  ON reviewer_role.user_id = app.current_user_id()
                 AND reviewer_role.revoked_at IS NULL
                WHERE escalation.conversation_id = messages.conversation_id
                  AND escalation.user_id = messages.user_id
                  AND escalation.status = 'resolved'
                  AND (
                      reviewer_role.role_key = 'admin'
                      OR (
                          reviewer_role.role_key = 'teacher'
                          AND escalation.reviewer_id = app.current_user_id()
                      )
                  )
                  AND identity.teacher_can_review_student(
                      app.current_user_id(), escalation.user_id
                  )
            )
        );

        DROP POLICY IF EXISTS teacher_escalation_notification_insert
            ON communications.notifications;
        CREATE POLICY teacher_escalation_notification_insert
        ON communications.notifications
        FOR INSERT
        WITH CHECK (
            type = 'escalation'
            AND (
                -- A student may notify only the assigned, currently authorized reviewer.
                EXISTS (
                    SELECT 1
                    FROM learning.escalations AS escalation
                    WHERE escalation.user_id = app.current_user_id()
                      AND escalation.status = 'open'
                      AND escalation.reviewer_id = notifications.user_id
                      AND identity.teacher_can_review_student(
                          escalation.reviewer_id, escalation.user_id
                      )
                )
                OR
                -- An unassigned escalation is routed only to active administrators.
                EXISTS (
                    SELECT 1
                    FROM learning.escalations AS escalation
                    WHERE escalation.user_id = app.current_user_id()
                      AND escalation.status = 'open'
                      AND escalation.reviewer_id IS NULL
                      AND identity.is_active_administrator(notifications.user_id)
                      AND identity.teacher_can_review_student(
                          notifications.user_id, escalation.user_id
                      )
                )
                OR
                -- A reviewer may notify the student after resolving the escalation.
                EXISTS (
                    SELECT 1
                    FROM learning.escalations AS escalation
                    JOIN identity.user_roles AS reviewer_role
                      ON reviewer_role.user_id = app.current_user_id()
                     AND reviewer_role.revoked_at IS NULL
                    WHERE escalation.user_id = notifications.user_id
                      AND escalation.status = 'resolved'
                      AND (
                          reviewer_role.role_key = 'admin'
                          OR (
                              reviewer_role.role_key = 'teacher'
                              AND escalation.reviewer_id = app.current_user_id()
                          )
                      )
                      AND identity.teacher_can_review_student(
                          app.current_user_id(), escalation.user_id
                      )
                )
            )
        );
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP POLICY IF EXISTS student_escalation_select ON learning.escalations;
        """
        DROP POLICY IF EXISTS teacher_escalation_notification_insert
            ON communications.notifications;
        CREATE POLICY teacher_escalation_notification_insert
        ON communications.notifications
        FOR INSERT
        WITH CHECK (
            type = 'escalation'
            AND EXISTS (
                SELECT 1
                FROM learning.escalations AS escalation
                JOIN identity.user_roles AS reviewer_role
                  ON reviewer_role.user_id = app.current_user_id()
                 AND reviewer_role.role_key IN ('teacher', 'admin')
                 AND reviewer_role.revoked_at IS NULL
                WHERE escalation.user_id = notifications.user_id
                  AND (
                      reviewer_role.role_key = 'admin'
                      OR escalation.reviewer_id = app.current_user_id()
                  )
                  AND escalation.status = 'resolved'
            )
        );

        DROP POLICY IF EXISTS teacher_escalation_message_insert ON learning.messages;
        CREATE POLICY teacher_escalation_message_insert
        ON learning.messages
        FOR INSERT
        WITH CHECK (
            role = 'assistant'
            AND EXISTS (
                SELECT 1
                FROM learning.escalations AS escalation
                JOIN identity.user_roles AS reviewer_role
                  ON reviewer_role.user_id = app.current_user_id()
                 AND reviewer_role.role_key IN ('teacher', 'admin')
                 AND reviewer_role.revoked_at IS NULL
                WHERE escalation.conversation_id = messages.conversation_id
                  AND escalation.user_id = messages.user_id
                  AND (
                      reviewer_role.role_key = 'admin'
                      OR escalation.reviewer_id = app.current_user_id()
                  )
                  AND escalation.status = 'resolved'
            )
        );

        DROP POLICY IF EXISTS teacher_escalation_message_read ON learning.messages;
        CREATE POLICY teacher_escalation_message_read
        ON learning.messages
        FOR SELECT
        USING (
            EXISTS (
                SELECT 1
                FROM learning.escalations AS escalation
                JOIN identity.user_roles AS reviewer_role
                  ON reviewer_role.user_id = app.current_user_id()
                 AND reviewer_role.role_key IN ('teacher', 'admin')
                 AND reviewer_role.revoked_at IS NULL
                WHERE escalation.conversation_id = messages.conversation_id
                  AND escalation.user_id = messages.user_id
                  AND (
                      reviewer_role.role_key = 'admin'
                      OR escalation.reviewer_id IS NULL
                      OR escalation.reviewer_id = app.current_user_id()
                  )
                  AND escalation.status IN ('open', 'in_review', 'resolved', 'closed')
            )
        );

        DROP POLICY IF EXISTS teacher_escalation_conversation_read
            ON learning.conversations;
        CREATE POLICY teacher_escalation_conversation_read
        ON learning.conversations
        FOR SELECT
        USING (
            EXISTS (
                SELECT 1
                FROM learning.escalations AS escalation
                JOIN identity.user_roles AS reviewer_role
                  ON reviewer_role.user_id = app.current_user_id()
                 AND reviewer_role.role_key IN ('teacher', 'admin')
                 AND reviewer_role.revoked_at IS NULL
                WHERE escalation.conversation_id = conversations.id
                  AND (
                      reviewer_role.role_key = 'admin'
                      OR escalation.reviewer_id IS NULL
                      OR escalation.reviewer_id = app.current_user_id()
                  )
                  AND escalation.status IN ('open', 'in_review', 'resolved', 'closed')
            )
        );

        DROP POLICY IF EXISTS teacher_escalation_update ON learning.escalations;
        CREATE POLICY teacher_escalation_update
        ON learning.escalations
        FOR UPDATE
        USING (
            EXISTS (
                SELECT 1 FROM identity.user_roles AS reviewer_role
                WHERE reviewer_role.user_id = app.current_user_id()
                  AND (
                      reviewer_role.role_key = 'admin'
                      OR (
                          reviewer_role.role_key = 'teacher'
                          AND (reviewer_id IS NULL OR reviewer_id = app.current_user_id())
                      )
                  )
                  AND reviewer_role.revoked_at IS NULL
            )
        )
        WITH CHECK (
            EXISTS (
                SELECT 1 FROM identity.user_roles AS reviewer_role
                WHERE reviewer_role.user_id = app.current_user_id()
                  AND (
                      reviewer_role.role_key = 'admin'
                      OR (
                          reviewer_role.role_key = 'teacher'
                          AND reviewer_id = app.current_user_id()
                      )
                  )
                  AND reviewer_role.revoked_at IS NULL
            )
        );

        DROP POLICY IF EXISTS teacher_escalation_select ON learning.escalations;
        CREATE POLICY teacher_escalation_select
        ON learning.escalations
        FOR SELECT
        USING (
            EXISTS (
                SELECT 1 FROM identity.user_roles AS reviewer_role
                WHERE reviewer_role.user_id = app.current_user_id()
                  AND (
                      reviewer_role.role_key = 'admin'
                      OR (
                          reviewer_role.role_key = 'teacher'
                          AND (reviewer_id IS NULL OR reviewer_id = app.current_user_id())
                      )
                  )
                  AND reviewer_role.revoked_at IS NULL
            )
        );
        """
    )
    op.execute("DROP FUNCTION IF EXISTS identity.is_active_administrator(uuid)")
