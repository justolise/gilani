"""Scope teacher escalation notifications to the current learner relationship.

Revision ID: 0035_teacher_notification_scope
Revises: 0034_teacher_revoke_boundary
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0035_teacher_notification_scope"
down_revision: str | Sequence[str] | None = "0034_teacher_revoke_boundary"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE communications.notifications
            ADD COLUMN student_id uuid NULL;

        ALTER TABLE communications.notifications
            ADD CONSTRAINT fk_notifications_student_id_users
            FOREIGN KEY (student_id)
            REFERENCES identity.users(id)
            ON DELETE SET NULL;

        CREATE INDEX ix_notifications_student_id
            ON communications.notifications(student_id);

        -- Extend the existing revocation helper so the notification copy is
        -- detached at the same irreversible boundary as the escalation itself.
        -- Reactivating a relationship must never make an old inbox item visible.
        CREATE OR REPLACE FUNCTION identity.clear_teacher_escalations(
            p_teacher_id uuid,
            p_student_id uuid DEFAULT NULL
        )
        RETURNS void
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, identity, learning, communications
        SET row_security = off
        AS $function$
        BEGIN
            IF identity.is_active_administrator(p_teacher_id) THEN
                RETURN;
            END IF;

            UPDATE learning.escalations
            SET reviewer_id = NULL,
                updated_at = pg_catalog.clock_timestamp()
            WHERE reviewer_id = p_teacher_id
              AND (p_student_id IS NULL OR user_id = p_student_id)
              AND NOT identity.teacher_can_review_student(p_teacher_id, user_id);

            UPDATE communications.notifications
            SET student_id = NULL,
                updated_at = pg_catalog.clock_timestamp()
            WHERE user_id = p_teacher_id
              AND (p_student_id IS NULL OR student_id = p_student_id)
              AND type = 'escalation'
              AND student_id IS NOT NULL
              AND NOT identity.teacher_can_review_student(p_teacher_id, student_id);
        END;
        $function$;

        REVOKE ALL ON FUNCTION
            identity.clear_teacher_escalations(uuid, uuid)
            FROM PUBLIC;

        -- Assignment revocation uses its own trigger from migration 0033.
        -- Route that trigger through the shared helper so both escalation
        -- reviewer links and notification copies are detached atomically.
        CREATE OR REPLACE FUNCTION
            identity.clear_escalation_reviewer_on_assignment_revocation()
        RETURNS trigger
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, identity, learning
        SET row_security = off
        AS $function$
        BEGIN
            IF OLD.status IS DISTINCT FROM 'revoked'
                AND NEW.status = 'revoked'
            THEN
                PERFORM identity.clear_teacher_escalations(
                    NEW.teacher_id,
                    NEW.student_id
                );
            END IF;

            RETURN NEW;
        END;
        $function$;

        REVOKE ALL ON FUNCTION
            identity.clear_escalation_reviewer_on_assignment_revocation()
            FROM PUBLIC;

        -- A student may attach only their own learner ID to an escalation
        -- notification sent to a teacher/admin. Other notification workflows
        -- continue to use NULL for this relationship-specific field.
        CREATE POLICY notifications_escalation_student_binding
        ON communications.notifications
        AS RESTRICTIVE
        FOR INSERT
        WITH CHECK (
            type <> 'escalation'
            OR student_id IS NULL
            OR student_id = app.current_user_id()
        );

        -- A teacher's escalation inbox entry is a derived copy of learner
        -- information. Keep it visible only while the live relationship is
        -- valid. Administrators retain their independent access. Older
        -- escalation notifications lack a student reference, so hide those
        -- from accounts with teacher-role history rather than leak them.
        DROP POLICY IF EXISTS notifications_escalation_student_binding
            ON communications.notifications;
        DROP POLICY IF EXISTS notifications_owner_select
            ON communications.notifications;

        CREATE POLICY notifications_owner_select
        ON communications.notifications
        FOR SELECT
        USING (
            user_id = app.current_user_id()
            AND (
                (
                    student_id IS NOT NULL
                    AND (
                        identity.is_active_administrator(app.current_user_id())
                        OR identity.teacher_can_review_student(
                            app.current_user_id(), student_id
                        )
                    )
                )
                OR (
                    student_id IS NULL
                    AND (
                        type <> 'escalation'
                        OR identity.is_active_administrator(app.current_user_id())
                        OR EXISTS (
                            SELECT 1
                            FROM identity.user_roles AS active_student_role
                            WHERE active_student_role.user_id = app.current_user_id()
                              AND active_student_role.role_key = 'student'
                              AND active_student_role.revoked_at IS NULL
                        )
                    )
                )
            )
        );
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP POLICY IF EXISTS notifications_owner_select
            ON communications.notifications;

        CREATE POLICY notifications_owner_select
        ON communications.notifications
        FOR SELECT
        USING (user_id = app.current_user_id());

        DROP INDEX IF EXISTS communications.ix_notifications_student_id;
        ALTER TABLE communications.notifications
            DROP CONSTRAINT IF EXISTS fk_notifications_student_id_users;
        ALTER TABLE communications.notifications
            DROP COLUMN IF EXISTS student_id;
        """
    )
