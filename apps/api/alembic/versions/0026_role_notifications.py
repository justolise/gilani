"""Authorize transactional notifications for teacher and school workflows.

Revision ID: 0026_role_notifications
Revises: 0025_teacher_escalation_scope
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0026_role_notifications"
down_revision: str | Sequence[str] | None = "0025_teacher_escalation_scope"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION identity.is_verified_teacher(p_user_id uuid)
        RETURNS boolean
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, identity
        SET row_security = off
        AS $function$
            SELECT EXISTS (
                SELECT 1
                FROM identity.users AS teacher
                JOIN identity.user_roles AS teacher_role
                  ON teacher_role.user_id = teacher.id
                 AND teacher_role.role_key = 'teacher'
                 AND teacher_role.revoked_at IS NULL
                JOIN identity.teacher_profiles AS teacher_profile
                  ON teacher_profile.user_id = teacher.id
                 AND teacher_profile.verification_status = 'verified'
                WHERE teacher.id = p_user_id
                  AND teacher.status = 'active'
                  AND teacher.email_verified_at IS NOT NULL
                  AND (
                      (
                          teacher_profile.application_type = 'independent'
                          AND teacher_profile.school_id IS NULL
                      )
                      OR (
                          teacher_profile.application_type = 'school'
                          AND teacher_profile.school_id IS NOT NULL
                          AND EXISTS (
                              SELECT 1
                              FROM identity.schools AS school
                              WHERE school.id = teacher_profile.school_id
                                AND school.status = 'verified'
                          )
                          AND EXISTS (
                              SELECT 1
                              FROM identity.school_memberships AS teacher_membership
                              WHERE teacher_membership.school_id = teacher_profile.school_id
                                AND teacher_membership.user_id = p_user_id
                                AND teacher_membership.member_role = 'teacher'
                                AND teacher_membership.status = 'active'
                          )
                      )
                  )
            );
        $function$;
        REVOKE ALL ON FUNCTION identity.is_verified_teacher(uuid) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION identity.is_verified_teacher(uuid) TO gilani_runtime;

        DROP POLICY IF EXISTS teacher_assignment_notification_insert
            ON communications.notifications;
        CREATE POLICY teacher_assignment_notification_insert
        ON communications.notifications
        FOR INSERT
        WITH CHECK (
            type = 'teacher_assignment'
            AND (
                -- Verified teachers may notify the requested student or end their
                -- own relationship. The assignment row is the authoritative link.
                (
                    identity.is_verified_teacher(app.current_user_id())
                    AND EXISTS (
                        SELECT 1
                        FROM identity.teacher_student_assignments AS assignment
                        WHERE assignment.teacher_id = app.current_user_id()
                          AND assignment.student_id = notifications.user_id
                          AND assignment.requested_by = app.current_user_id()
                          AND assignment.status IN ('pending', 'revoked')
                    )
                )
                OR
                -- Students may notify only the teacher on their own relationship
                -- after accepting, declining, or ending that relationship.
                (
                    EXISTS (
                        SELECT 1
                        FROM identity.users AS student
                        JOIN identity.user_roles AS student_role
                          ON student_role.user_id = student.id
                         AND student_role.role_key = 'student'
                         AND student_role.revoked_at IS NULL
                        JOIN identity.teacher_student_assignments AS assignment
                          ON assignment.student_id = student.id
                        WHERE student.id = app.current_user_id()
                          AND student.status = 'active'
                          AND assignment.teacher_id = notifications.user_id
                          AND assignment.status IN ('active', 'declined', 'revoked')
                    )
                )
                OR
                -- Administrators may notify participants when they revoke access.
                (
                    identity.is_active_administrator(app.current_user_id())
                    AND EXISTS (
                        SELECT 1
                        FROM identity.teacher_student_assignments AS assignment
                        WHERE assignment.status = 'revoked'
                          AND (
                              assignment.student_id = notifications.user_id
                              OR assignment.teacher_id = notifications.user_id
                          )
                    )
                )
            )
        );

        DROP POLICY IF EXISTS school_membership_notification_insert
            ON communications.notifications;
        CREATE POLICY school_membership_notification_insert
        ON communications.notifications
        FOR INSERT
        WITH CHECK (
            type = 'school_membership'
            AND identity.is_active_administrator(app.current_user_id())
            AND (
                EXISTS (
                    SELECT 1
                    FROM identity.school_memberships AS membership
                    WHERE membership.user_id = notifications.user_id
                      AND membership.reviewed_by = app.current_user_id()
                      AND membership.status IN ('active', 'rejected', 'revoked')
                )
                OR EXISTS (
                    SELECT 1
                    FROM identity.teacher_profiles AS teacher_profile
                    JOIN identity.schools AS school
                      ON school.id = teacher_profile.school_id
                    WHERE teacher_profile.user_id = notifications.user_id
                      AND teacher_profile.verification_status = 'suspended'
                      AND school.reviewed_by = app.current_user_id()
                      AND school.status IN ('rejected', 'suspended')
                )
            )
        );

        DROP POLICY IF EXISTS admin_announcement_notification_insert
            ON communications.notifications;
        CREATE POLICY admin_announcement_notification_insert
        ON communications.notifications
        FOR INSERT
        WITH CHECK (
            type = 'announcement'
            AND identity.is_active_administrator(app.current_user_id())
            AND EXISTS (
                SELECT 1
                FROM identity.users AS recipient
                WHERE recipient.id = notifications.user_id
            )
        );
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP POLICY IF EXISTS admin_announcement_notification_insert
            ON communications.notifications;
        DROP POLICY IF EXISTS school_membership_notification_insert
            ON communications.notifications;
        DROP POLICY IF EXISTS teacher_assignment_notification_insert
            ON communications.notifications;
        DROP FUNCTION IF EXISTS identity.is_verified_teacher(uuid);
        """
    )
