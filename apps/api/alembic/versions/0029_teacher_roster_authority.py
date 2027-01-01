"""Require live verified-teacher authority for school roster reads.

Revision ID: 0029_teacher_roster_authority
Revises: 0028_notification_insert_scope
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0029_teacher_roster_authority"
down_revision: str | Sequence[str] | None = "0028_notification_insert_scope"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION identity.list_school_student_roster(
            p_school_id uuid,
            p_search text DEFAULT NULL,
            p_limit integer DEFAULT 100,
            p_offset integer DEFAULT 0
        )
        RETURNS TABLE (
            student_id uuid,
            display_name text,
            grade_level text,
            curriculum text,
            total_count bigint
        )
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, identity
        SET row_security = off
        AS $function$
            SELECT
                student.id,
                COALESCE(
                    NULLIF(student_profile.display_name, ''),
                    split_part(student.email, '@', 1)
                ),
                student_profile.grade_level,
                student_profile.curriculum,
                count(*) OVER ()
            FROM identity.school_memberships AS membership
            JOIN identity.users AS student
              ON student.id = membership.user_id
            JOIN identity.user_roles AS student_role
              ON student_role.user_id = student.id
             AND student_role.role_key = 'student'
             AND student_role.revoked_at IS NULL
            LEFT JOIN identity.user_profiles AS student_profile
              ON student_profile.user_id = student.id
            WHERE membership.school_id = p_school_id
              AND membership.member_role = 'student'
              AND membership.status = 'active'
              AND student.status = 'active'
              AND EXISTS (
                  SELECT 1
                  FROM identity.schools school
                  WHERE school.id = p_school_id
                    AND school.status = 'verified'
              )
              AND identity.is_verified_teacher(app.current_user_id())
              AND identity.has_active_school_membership(
                  p_school_id,
                  app.current_user_id(),
                  'teacher'
              )
              AND (
                  p_search IS NULL
                  OR student_profile.display_name ILIKE '%' || p_search || '%'
                  OR student_profile.grade_level ILIKE '%' || p_search || '%'
              )
            ORDER BY student_profile.display_name NULLS LAST, student.created_at DESC
            LIMIT LEAST(GREATEST(COALESCE(p_limit, 100), 1), 100)
            OFFSET GREATEST(COALESCE(p_offset, 0), 0)
        $function$;

        REVOKE ALL ON FUNCTION
            identity.list_school_student_roster(uuid, text, integer, integer) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION
            identity.list_school_student_roster(uuid, text, integer, integer) TO gilani_runtime;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION identity.list_school_student_roster(
            p_school_id uuid,
            p_search text DEFAULT NULL,
            p_limit integer DEFAULT 100,
            p_offset integer DEFAULT 0
        )
        RETURNS TABLE (
            student_id uuid,
            display_name text,
            grade_level text,
            curriculum text,
            total_count bigint
        )
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, identity
        SET row_security = off
        AS $function$
            SELECT
                student.id,
                COALESCE(
                    NULLIF(student_profile.display_name, ''),
                    split_part(student.email, '@', 1)
                ),
                student_profile.grade_level,
                student_profile.curriculum,
                count(*) OVER ()
            FROM identity.school_memberships AS membership
            JOIN identity.users AS student
              ON student.id = membership.user_id
            JOIN identity.user_roles AS student_role
              ON student_role.user_id = student.id
             AND student_role.role_key = 'student'
             AND student_role.revoked_at IS NULL
            LEFT JOIN identity.user_profiles AS student_profile
              ON student_profile.user_id = student.id
            WHERE membership.school_id = p_school_id
              AND membership.member_role = 'student'
              AND membership.status = 'active'
              AND student.status = 'active'
              AND EXISTS (
                  SELECT 1
                  FROM identity.schools school
                  WHERE school.id = p_school_id
                    AND school.status = 'verified'
              )
              AND EXISTS (
                  SELECT 1
                  FROM identity.user_roles teacher_role
                  WHERE teacher_role.user_id = app.current_user_id()
                    AND teacher_role.role_key = 'teacher'
                    AND teacher_role.revoked_at IS NULL
              )
              AND EXISTS (
                  SELECT 1
                  FROM identity.teacher_profiles teacher_profile
                  WHERE teacher_profile.user_id = app.current_user_id()
                    AND teacher_profile.verification_status = 'verified'
              )
              AND identity.has_active_school_membership(
                  p_school_id,
                  app.current_user_id(),
                  'teacher'
              )
              AND (
                  p_search IS NULL
                  OR student_profile.display_name ILIKE '%' || p_search || '%'
                  OR student_profile.grade_level ILIKE '%' || p_search || '%'
              )
            ORDER BY student_profile.display_name NULLS LAST, student.created_at DESC
            LIMIT LEAST(GREATEST(COALESCE(p_limit, 100), 1), 100)
            OFFSET GREATEST(COALESCE(p_offset, 0), 0)
        $function$;
        """
    )
