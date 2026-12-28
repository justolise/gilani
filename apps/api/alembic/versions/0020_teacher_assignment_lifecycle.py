"""Harden teacher assignment transitions and expose pending teacher details to students.

Revision ID: 0020_teacher_assign_lifecycle
Revises: 0019_teacher_application_actions
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0020_teacher_assign_lifecycle"
down_revision: str | Sequence[str] | None = "0019_teacher_application_actions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
        CREATE OR REPLACE FUNCTION identity.has_teacher_assignment_relationship(
            teacher_user_id uuid,
            student_user_id uuid
        )
        RETURNS boolean
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, identity
        SET row_security = off
        AS $function$
            SELECT EXISTS (
                SELECT 1
                FROM identity.teacher_student_assignments assignment
                WHERE assignment.teacher_id = teacher_user_id
                  AND assignment.student_id = student_user_id
                  AND assignment.status IN ('pending', 'active', 'declined', 'revoked')
            );
        $function$;
        REVOKE ALL ON FUNCTION
            identity.has_teacher_assignment_relationship(uuid, uuid) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION
            identity.has_teacher_assignment_relationship(uuid, uuid) TO gilani_runtime;
    """)

    op.execute("""
        CREATE POLICY student_assigned_teacher_profile_read
        ON identity.teacher_profiles
        FOR SELECT USING (
            identity.has_teacher_assignment_relationship(
                teacher_profiles.user_id, app.current_user_id()
            )
        )
    """)
    op.execute("""
        DROP POLICY IF EXISTS student_assigned_teacher_user_profile_read
        ON identity.user_profiles
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION identity.assigned_teacher_display_name(
            teacher_user_id uuid
        )
        RETURNS text
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, identity
        SET row_security = off
        AS $function$
            SELECT user_profile.display_name
            FROM identity.user_profiles AS user_profile
            WHERE user_profile.user_id = teacher_user_id
              AND EXISTS (
                  SELECT 1
                  FROM identity.teacher_student_assignments AS assignment
                  WHERE assignment.teacher_id = teacher_user_id
                    AND assignment.student_id = app.current_user_id()
                    AND assignment.status IN ('pending', 'active', 'declined', 'revoked')
              )
            LIMIT 1
        $function$;
        REVOKE ALL ON FUNCTION
            identity.assigned_teacher_display_name(uuid) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION
            identity.assigned_teacher_display_name(uuid) TO gilani_runtime;
    """)

    op.execute("""
        DROP POLICY IF EXISTS teacher_assignments_student_response
        ON identity.teacher_student_assignments
    """)
    op.execute("""
        CREATE POLICY teacher_assignments_student_response
        ON identity.teacher_student_assignments
        FOR UPDATE
        USING (
            student_id = app.current_user_id()
            AND status = 'pending'
        )
        WITH CHECK (
            student_id = app.current_user_id()
            AND status IN ('active', 'declined')
            AND EXISTS (
                SELECT 1
                FROM identity.user_roles student_role
                WHERE student_role.user_id = app.current_user_id()
                  AND student_role.role_key = 'student'
                  AND student_role.revoked_at IS NULL
            )
            AND (
                status = 'declined'
                OR (
                    EXISTS (
                        SELECT 1
                        FROM identity.user_roles teacher_role
                        WHERE teacher_role.user_id = teacher_student_assignments.teacher_id
                          AND teacher_role.role_key = 'teacher'
                          AND teacher_role.revoked_at IS NULL
                    )
                    AND EXISTS (
                        SELECT 1
                        FROM identity.teacher_profiles teacher_profile
                        WHERE teacher_profile.user_id = teacher_student_assignments.teacher_id
                          AND teacher_profile.verification_status = 'verified'
                    )
                    AND (
                        teacher_student_assignments.school_id IS NULL
                        OR (
                            EXISTS (
                                SELECT 1
                                FROM identity.schools school
                                WHERE school.id = teacher_student_assignments.school_id
                                  AND school.status = 'verified'
                            )
                            AND identity.has_active_school_membership(
                                teacher_student_assignments.school_id,
                                teacher_student_assignments.teacher_id,
                                'teacher'
                            )
                            AND identity.has_active_school_membership(
                                teacher_student_assignments.school_id,
                                teacher_student_assignments.student_id,
                                'student'
                            )
                        )
                    )
                )
            )
        )
    """)

    op.execute("""
        CREATE POLICY teacher_assignments_student_end_active
        ON identity.teacher_student_assignments
        FOR UPDATE
        USING (
            student_id = app.current_user_id()
            AND status = 'active'
        )
        WITH CHECK (
            student_id = app.current_user_id()
            AND status = 'revoked'
            AND EXISTS (
                SELECT 1
                FROM identity.user_roles student_role
                WHERE student_role.user_id = app.current_user_id()
                  AND student_role.role_key = 'student'
                  AND student_role.revoked_at IS NULL
            )
        )
    """)

    op.execute("""
        CREATE OR REPLACE FUNCTION identity.prevent_teacher_assignment_identity_change()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, identity
        AS $function$
        BEGIN
            IF NEW.teacher_id IS DISTINCT FROM OLD.teacher_id
                OR NEW.student_id IS DISTINCT FROM OLD.student_id
                OR NEW.school_id IS DISTINCT FROM OLD.school_id
                OR NEW.requested_by IS DISTINCT FROM OLD.requested_by
                OR NEW.created_at IS DISTINCT FROM OLD.created_at
            THEN
                RAISE EXCEPTION 'Teacher-student assignment identity is immutable'
                    USING ERRCODE = '42501';
            END IF;
            RETURN NEW;
        END;
        $function$;
    """)

    op.execute("""
        CREATE OR REPLACE FUNCTION identity.guard_teacher_assignment_state_transition()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, identity
        AS $function$
        DECLARE
            actor_id uuid := app.current_user_id();
            actor_is_admin boolean;
        BEGIN
            SELECT EXISTS (
                SELECT 1
                FROM identity.user_roles user_role
                WHERE user_role.user_id = actor_id
                  AND user_role.role_key = 'admin'
                  AND user_role.revoked_at IS NULL
            ) INTO actor_is_admin;

            IF actor_is_admin THEN
                RETURN NEW;
            END IF;

            IF actor_id = OLD.student_id THEN
                IF OLD.status = 'pending' AND NEW.status IN ('active', 'declined') THEN
                    IF NEW.status = 'active' THEN
                        NEW.accepted_at := now();
                        NEW.ended_at := NULL;
                    ELSE
                        NEW.accepted_at := NULL;
                        NEW.ended_at := now();
                    END IF;
                ELSIF OLD.status = 'active' AND NEW.status = 'revoked' THEN
                    NEW.accepted_at := OLD.accepted_at;
                    NEW.ended_at := now();
                ELSE
                    RAISE EXCEPTION 'Students can accept or decline pending requests and end active relationships'
                        USING ERRCODE = '42501';
                END IF;
            ELSIF actor_id = OLD.teacher_id THEN
                IF OLD.status NOT IN ('pending', 'active')
                    OR NEW.status <> 'revoked'
                THEN
                    RAISE EXCEPTION 'Teachers can only revoke pending or active relationships'
                        USING ERRCODE = '42501';
                END IF;

                NEW.accepted_at := OLD.accepted_at;
                NEW.ended_at := now();
            ELSE
                RAISE EXCEPTION 'Only an assignment participant or administrator can change relationship status'
                    USING ERRCODE = '42501';
            END IF;

            RETURN NEW;
        END;
        $function$;
        REVOKE ALL ON FUNCTION
            identity.guard_teacher_assignment_state_transition() FROM PUBLIC;
        CREATE TRIGGER trg_teacher_assignment_state_guard
        BEFORE UPDATE ON identity.teacher_student_assignments
        FOR EACH ROW
        EXECUTE FUNCTION identity.guard_teacher_assignment_state_transition();
    """)


def downgrade() -> None:
    op.execute("""
        DROP TRIGGER IF EXISTS trg_teacher_assignment_state_guard
        ON identity.teacher_student_assignments
    """)
    op.execute("""
        DROP FUNCTION IF EXISTS identity.guard_teacher_assignment_state_transition()
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION identity.prevent_teacher_assignment_identity_change()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, identity
        AS $function$
        BEGIN
            IF NEW.teacher_id IS DISTINCT FROM OLD.teacher_id
                OR NEW.student_id IS DISTINCT FROM OLD.student_id
                OR NEW.school_id IS DISTINCT FROM OLD.school_id
                OR NEW.requested_by IS DISTINCT FROM OLD.requested_by
            THEN
                RAISE EXCEPTION 'Teacher-student assignment participants are immutable'
                    USING ERRCODE = '42501';
            END IF;
            RETURN NEW;
        END;
        $function$;
    """)

    op.execute("""
        DROP POLICY IF EXISTS teacher_assignments_student_end_active
        ON identity.teacher_student_assignments
    """)
    op.execute("""
        DROP POLICY IF EXISTS student_assigned_teacher_profile_read
        ON identity.teacher_profiles
    """)
    op.execute("""
        DROP FUNCTION IF EXISTS identity.assigned_teacher_display_name(uuid)
    """)
    op.execute("""
        DROP FUNCTION IF EXISTS identity.has_teacher_assignment_relationship(uuid, uuid)
    """)
    op.execute("""
        DROP POLICY IF EXISTS student_assigned_teacher_user_profile_read
        ON identity.user_profiles
    """)

    op.execute("""
        DROP POLICY IF EXISTS teacher_assignments_student_response
        ON identity.teacher_student_assignments
    """)
    op.execute("""
        CREATE POLICY teacher_assignments_student_response
        ON identity.teacher_student_assignments
        FOR UPDATE
        USING (student_id = app.current_user_id() AND status = 'pending')
        WITH CHECK (
            student_id = app.current_user_id()
            AND status IN ('active', 'declined')
            AND EXISTS (
                SELECT 1 FROM identity.user_roles student_role
                WHERE student_role.user_id = app.current_user_id()
                  AND student_role.role_key = 'student'
                  AND student_role.revoked_at IS NULL
            )
            AND (
                school_id IS NULL
                OR identity.has_active_school_membership(
                    teacher_student_assignments.school_id,
                    teacher_student_assignments.student_id,
                    'student'
                )
            )
        )
    """)
