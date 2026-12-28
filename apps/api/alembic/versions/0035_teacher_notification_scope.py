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
        -- The portable baseline creates tables from current SQLAlchemy metadata.
        -- IF NOT EXISTS supports both that fresh-database path and upgrades from
        -- a database already sitting at revision 0034.
        ALTER TABLE communications.notifications
            ADD COLUMN IF NOT EXISTS student_id uuid NULL;

        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1
                FROM pg_constraint
                WHERE conrelid = 'communications.notifications'::regclass
                  AND conname = 'fk_notifications_student_id_users'
            ) THEN
                ALTER TABLE communications.notifications
                    ADD CONSTRAINT fk_notifications_student_id_users
                    FOREIGN KEY (student_id)
                    REFERENCES identity.users(id)
                    ON DELETE SET NULL;
            END IF;
        END;
        $$;

        CREATE INDEX IF NOT EXISTS ix_notifications_student_id
            ON communications.notifications(student_id);

        -- Extend the existing revocation helper so the notification copy is
        -- detached at the same irreversible boundary as the escalation itself.
        CREATE OR REPLACE FUNCTION identity.clear_teacher_escalations(
            p_teacher_id uuid,
            p_student_id uuid DEFAULT NULL
        )
        RETURNS void
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, identity, learning, communications, commerce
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

            -- Remove learner details from queued email payloads as well. The
            -- worker still performs its own live check to close the delivery race.
            UPDATE commerce.outbox_events
            SET payload = pg_catalog.jsonb_build_object(
                    'suppressed', true,
                    'reason', 'teacher_student_relationship_revoked'
                ),
                status = 'processed',
                next_attempt_at = NULL,
                processed_at = pg_catalog.clock_timestamp()
            WHERE event_type = 'learning.escalation_created'
              AND status = 'pending'
              AND payload ->> 'teacher_id' = p_teacher_id::text
              AND payload ->> 'student_id' ~*
                  '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}
        END;
        $function$;

        REVOKE ALL ON FUNCTION
            identity.clear_teacher_escalations(uuid, uuid)
            FROM PUBLIC;

        -- Assignment revocation has its own trigger from migration 0033.
        -- Route it through the shared helper so both derived records are detached.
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
                -- Ending this explicit assignment unassigns the escalation even
                -- if the pair also shares a school-wide relationship.
                UPDATE learning.escalations
                SET reviewer_id = NULL,
                    updated_at = pg_catalog.clock_timestamp()
                WHERE user_id = NEW.student_id
                  AND reviewer_id = NEW.teacher_id;

                UPDATE communications.notifications
                SET student_id = NULL,
                    updated_at = pg_catalog.clock_timestamp()
                WHERE user_id = NEW.teacher_id
                  AND student_id = NEW.student_id
                  AND type = 'escalation';

                UPDATE commerce.outbox_events
                SET payload = pg_catalog.jsonb_build_object(
                        'suppressed', true,
                        'reason', 'teacher_assignment_revoked'
                    ),
                    status = 'processed',
                    next_attempt_at = NULL,
                    processed_at = pg_catalog.clock_timestamp()
                WHERE event_type = 'learning.escalation_created'
                  AND status = 'pending'
                  AND payload ->> 'teacher_id' = NEW.teacher_id::text
                  AND payload ->> 'student_id' = NEW.student_id::text;
            END IF;

            RETURN NEW;
        END;
        $function$;

        REVOKE ALL ON FUNCTION
            identity.clear_escalation_reviewer_on_assignment_revocation()
            FROM PUBLIC;

        DROP POLICY IF EXISTS notifications_escalation_student_binding
            ON communications.notifications;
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
        -- valid. Students keep their own teacher-reply notifications, and
        -- administrators retain independent access.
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
        DROP POLICY IF EXISTS notifications_escalation_student_binding
            ON communications.notifications;
        DROP POLICY IF EXISTS notifications_owner_select
            ON communications.notifications;
        CREATE POLICY notifications_owner_select
        ON communications.notifications
        FOR SELECT
        USING (user_id = app.current_user_id());

        -- Restore the 0034 helper before removing the notification column.
        CREATE OR REPLACE FUNCTION identity.clear_teacher_escalations(
            p_teacher_id uuid,
            p_student_id uuid DEFAULT NULL
        )
        RETURNS void
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, identity, learning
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
        END;
        $function$;

        -- Restore the 0033 assignment trigger body.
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
                UPDATE learning.escalations
                SET reviewer_id = NULL,
                    updated_at = pg_catalog.clock_timestamp()
                WHERE user_id = NEW.student_id
                  AND reviewer_id = NEW.teacher_id;
            END IF;

            RETURN NEW;
        END;
        $function$;

        DROP INDEX IF EXISTS communications.ix_notifications_student_id;
        ALTER TABLE communications.notifications
            DROP CONSTRAINT IF EXISTS fk_notifications_student_id_users;
        ALTER TABLE communications.notifications
            DROP COLUMN IF EXISTS student_id;
        """
    )

              AND (
                  p_student_id IS NULL
                  OR payload ->> 'student_id' = p_student_id::text
              )
              AND NOT identity.teacher_can_review_student(
                  p_teacher_id, (payload ->> 'student_id')::uuid
              );
        END;
        $function$;

        REVOKE ALL ON FUNCTION
            identity.clear_teacher_escalations(uuid, uuid)
            FROM PUBLIC;

        -- Assignment revocation has its own trigger from migration 0033.
        -- Route it through the shared helper so both derived records are detached.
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

        DROP POLICY IF EXISTS notifications_escalation_student_binding
            ON communications.notifications;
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
        -- valid. Students keep their own teacher-reply notifications, and
        -- administrators retain independent access.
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
        DROP POLICY IF EXISTS notifications_escalation_student_binding
            ON communications.notifications;
        DROP POLICY IF EXISTS notifications_owner_select
            ON communications.notifications;
        CREATE POLICY notifications_owner_select
        ON communications.notifications
        FOR SELECT
        USING (user_id = app.current_user_id());

        -- Restore the 0034 helper before removing the notification column.
        CREATE OR REPLACE FUNCTION identity.clear_teacher_escalations(
            p_teacher_id uuid,
            p_student_id uuid DEFAULT NULL
        )
        RETURNS void
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, identity, learning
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
        END;
        $function$;

        -- Restore the 0033 assignment trigger body.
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
                UPDATE learning.escalations
                SET reviewer_id = NULL,
                    updated_at = pg_catalog.clock_timestamp()
                WHERE user_id = NEW.student_id
                  AND reviewer_id = NEW.teacher_id;
            END IF;

            RETURN NEW;
        END;
        $function$;

        DROP INDEX IF EXISTS communications.ix_notifications_student_id;
        ALTER TABLE communications.notifications
            DROP CONSTRAINT IF EXISTS fk_notifications_student_id_users;
        ALTER TABLE communications.notifications
            DROP COLUMN IF EXISTS student_id;
        """
    )
