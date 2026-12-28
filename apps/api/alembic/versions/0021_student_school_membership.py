"""Add student school membership review and teacher roster access.

Revision ID: 0021_student_school_membership
Revises: 0020_teacher_assign_lifecycle
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0021_student_school_membership"
down_revision: str | Sequence[str] | None = "0020_teacher_assign_lifecycle"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "school_memberships",
        sa.Column("review_note", sa.Text(), nullable=True),
        schema="identity",
    )

    op.execute("""
        CREATE OR REPLACE FUNCTION identity.prevent_school_membership_identity_change()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, identity
        AS $function$
        DECLARE
            actor_id uuid := app.current_user_id();
            actor_is_admin boolean;
        BEGIN
            IF NEW.school_id IS DISTINCT FROM OLD.school_id
                OR NEW.user_id IS DISTINCT FROM OLD.user_id
                OR NEW.created_at IS DISTINCT FROM OLD.created_at
            THEN
                RAISE EXCEPTION 'School membership identity is immutable'
                    USING ERRCODE = '42501';
            END IF;

            SELECT EXISTS (
                SELECT 1
                FROM identity.user_roles AS user_role
                WHERE user_role.user_id = actor_id
                  AND user_role.role_key = 'admin'
                  AND user_role.revoked_at IS NULL
            ) INTO actor_is_admin;

            IF NEW.member_role IS DISTINCT FROM OLD.member_role AND NOT actor_is_admin THEN
                RAISE EXCEPTION 'Only an administrator can change a school membership role'
                    USING ERRCODE = '42501';
            END IF;

            IF NOT actor_is_admin THEN
                IF actor_id IS DISTINCT FROM OLD.user_id THEN
                    RAISE EXCEPTION
                        'Only the member or an administrator can update a school membership'
                        USING ERRCODE = '42501';
                END IF;

                IF NEW.reviewed_by IS DISTINCT FROM OLD.reviewed_by
                    OR NEW.reviewed_at IS DISTINCT FROM OLD.reviewed_at
                    OR NEW.review_note IS DISTINCT FROM OLD.review_note
                THEN
                    IF NOT (
                        NEW.status = 'pending'
                        AND OLD.status IN ('rejected', 'revoked')
                        AND NEW.reviewed_by IS NULL
                        AND NEW.reviewed_at IS NULL
                        AND NEW.review_note IS NULL
                    )
                    THEN
                        RAISE EXCEPTION 'Members cannot change school membership review metadata'
                            USING ERRCODE = '42501';
                    END IF;
                END IF;

                IF NEW.status IS DISTINCT FROM OLD.status
                    AND NOT (
                        (OLD.status = 'pending' AND NEW.status = 'revoked')
                        OR (
                            OLD.status IN ('rejected', 'revoked')
                            AND NEW.status = 'pending'
                        )
                    )
                THEN
                    RAISE EXCEPTION 'Invalid self-service school membership transition'
                        USING ERRCODE = '42501';
                END IF;
            END IF;

            RETURN NEW;
        END;
        $function$;
    """)

    op.execute("""
        DROP POLICY IF EXISTS school_memberships_request_own
        ON identity.school_memberships
    """)
    op.execute("""
        CREATE POLICY school_memberships_request_own
        ON identity.school_memberships
        FOR INSERT WITH CHECK (
            user_id = app.current_user_id()
            AND status = 'pending'
            AND (
                (
                    member_role = 'student'
                    AND EXISTS (
                        SELECT 1
                        FROM identity.user_roles student_role
                        WHERE student_role.user_id = app.current_user_id()
                          AND student_role.role_key = 'student'
                          AND student_role.revoked_at IS NULL
                    )
                    AND EXISTS (
                        SELECT 1
                        FROM identity.schools school
                        WHERE school.id = school_memberships.school_id
                          AND school.status = 'verified'
                    )
                )
                OR (
                    member_role = 'teacher'
                    AND EXISTS (
                        SELECT 1
                        FROM identity.teacher_applications application
                        WHERE application.user_id = app.current_user_id()
                          AND application.school_id = school_memberships.school_id
                          AND application.application_type = 'school'
                          AND application.status IN ('pending', 'needs_information')
                    )
                )
            )
        )
    """)

    op.execute("""
        CREATE POLICY school_memberships_teacher_roster_read
        ON identity.school_memberships
        FOR SELECT USING (
            member_role = 'student'
            AND status = 'active'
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
            AND EXISTS (
                SELECT 1
                FROM identity.schools school
                WHERE school.id = school_memberships.school_id
                  AND school.status = 'verified'
            )
            AND identity.has_active_school_membership(
                school_memberships.school_id,
                app.current_user_id(),
                'teacher'
            )
        )
    """)

    op.execute("""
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
        REVOKE ALL ON FUNCTION
            identity.list_school_student_roster(uuid, text, integer, integer) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION
            identity.list_school_student_roster(uuid, text, integer, integer) TO gilani_runtime;
    """)


def downgrade() -> None:
    op.execute("""
        DROP FUNCTION IF EXISTS
            identity.list_school_student_roster(uuid, text, integer, integer)
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION identity.prevent_school_membership_identity_change()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, identity
        AS $function$
        DECLARE
            actor_id uuid := app.current_user_id();
            actor_is_admin boolean;
        BEGIN
            IF NEW.school_id IS DISTINCT FROM OLD.school_id
                OR NEW.user_id IS DISTINCT FROM OLD.user_id
                OR NEW.created_at IS DISTINCT FROM OLD.created_at
            THEN
                RAISE EXCEPTION 'School membership identity is immutable'
                    USING ERRCODE = '42501';
            END IF;

            SELECT EXISTS (
                SELECT 1
                FROM identity.user_roles AS user_role
                WHERE user_role.user_id = actor_id
                  AND user_role.role_key = 'admin'
                  AND user_role.revoked_at IS NULL
            ) INTO actor_is_admin;

            IF NEW.member_role IS DISTINCT FROM OLD.member_role AND NOT actor_is_admin THEN
                RAISE EXCEPTION 'Only an administrator can change a school membership role'
                    USING ERRCODE = '42501';
            END IF;

            IF NOT actor_is_admin THEN
                IF actor_id IS DISTINCT FROM OLD.user_id THEN
                    RAISE EXCEPTION
                        'Only the member or an administrator can update a school membership'
                        USING ERRCODE = '42501';
                END IF;

                IF NEW.reviewed_by IS DISTINCT FROM OLD.reviewed_by
                    OR NEW.reviewed_at IS DISTINCT FROM OLD.reviewed_at
                THEN
                    IF NOT (
                        NEW.status = 'pending'
                        AND OLD.status IN ('rejected', 'revoked')
                        AND NEW.reviewed_by IS NULL
                        AND NEW.reviewed_at IS NULL
                    )
                    THEN
                        RAISE EXCEPTION 'Members cannot change school membership review metadata'
                            USING ERRCODE = '42501';
                    END IF;
                END IF;

                IF NEW.status IS DISTINCT FROM OLD.status
                    AND NOT (
                        (OLD.status = 'pending' AND NEW.status = 'revoked')
                        OR (
                            OLD.status IN ('rejected', 'revoked')
                            AND NEW.status = 'pending'
                        )
                    )
                THEN
                    RAISE EXCEPTION 'Invalid self-service school membership transition'
                        USING ERRCODE = '42501';
                END IF;
            END IF;

            RETURN NEW;
        END;
        $function$;
    """)
    op.execute("""
        DROP POLICY IF EXISTS school_memberships_teacher_roster_read
        ON identity.school_memberships
    """)
    op.execute("""
        DROP POLICY IF EXISTS school_memberships_request_own
        ON identity.school_memberships
    """)
    op.execute("""
        CREATE POLICY school_memberships_request_own
        ON identity.school_memberships
        FOR INSERT WITH CHECK (
            user_id = app.current_user_id()
            AND status = 'pending'
            AND member_role IN ('teacher', 'student')
        )
    """)
