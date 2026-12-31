"""Add a narrowly scoped teacher/student review authorization function.

Revision ID: 0024_teacher_review_scope
Revises: 0023_teacher_roles_merge
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0024_teacher_review_scope"
down_revision: str | Sequence[str] | None = "0023_teacher_roles_merge"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION identity.teacher_can_review_student(
            p_teacher_id uuid,
            p_student_id uuid
        )
        RETURNS boolean
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, identity
        SET row_security = off
        AS $function$
            SELECT
                EXISTS (
                    SELECT 1
                    FROM identity.users AS student
                    JOIN identity.user_roles AS student_role
                      ON student_role.user_id = student.id
                     AND student_role.role_key = 'student'
                     AND student_role.revoked_at IS NULL
                    WHERE student.id = p_student_id
                      AND student.status = 'active'
                )
                AND (
                    EXISTS (
                        SELECT 1
                        FROM identity.users AS administrator
                        JOIN identity.user_roles AS admin_role
                          ON admin_role.user_id = administrator.id
                         AND admin_role.role_key = 'admin'
                         AND admin_role.revoked_at IS NULL
                        WHERE administrator.id = p_teacher_id
                          AND administrator.status = 'active'
                          AND administrator.email_verified_at IS NOT NULL
                    )
                    OR EXISTS (
                        SELECT 1
                        FROM identity.users AS teacher
                        JOIN identity.user_roles AS teacher_role
                          ON teacher_role.user_id = teacher.id
                         AND teacher_role.role_key = 'teacher'
                         AND teacher_role.revoked_at IS NULL
                        JOIN identity.teacher_profiles AS teacher_profile
                          ON teacher_profile.user_id = teacher.id
                         AND teacher_profile.verification_status = 'verified'
                        WHERE teacher.id = p_teacher_id
                          AND teacher.status = 'active'
                          AND teacher.email_verified_at IS NOT NULL
                          AND (
                              (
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
                                        AND teacher_membership.user_id = p_teacher_id
                                        AND teacher_membership.member_role = 'teacher'
                                        AND teacher_membership.status = 'active'
                                  )
                                  AND EXISTS (
                                      SELECT 1
                                      FROM identity.school_memberships AS student_membership
                                      WHERE student_membership.school_id = teacher_profile.school_id
                                        AND student_membership.user_id = p_student_id
                                        AND student_membership.member_role = 'student'
                                        AND student_membership.status = 'active'
                                  )
                              )
                              OR (
                                  teacher_profile.application_type = 'independent'
                                  AND EXISTS (
                                      SELECT 1
                                      FROM identity.teacher_student_assignments AS assignment
                                      WHERE assignment.teacher_id = p_teacher_id
                                        AND assignment.student_id = p_student_id
                                        AND assignment.status = 'active'
                                  )
                              )
                          )
                    )
                );
        $function$;
        REVOKE ALL ON FUNCTION
            identity.teacher_can_review_student(uuid, uuid) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION
            identity.teacher_can_review_student(uuid, uuid) TO gilani_runtime;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP FUNCTION IF EXISTS
            identity.teacher_can_review_student(uuid, uuid)
        """
    )
