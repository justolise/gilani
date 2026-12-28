"""Allow applicants to edit or withdraw their own open applications.

Revision ID: 0019_teacher_application_actions
Revises: 0018_teacher_scope
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0019_teacher_application_actions"
down_revision: str | Sequence[str] | None = "0018_teacher_scope"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "DROP POLICY IF EXISTS teacher_applications_edit_pending_own "
        "ON identity.teacher_applications"
    )
    op.execute("""
        CREATE POLICY teacher_applications_edit_pending_own
        ON identity.teacher_applications
        FOR UPDATE
        USING (
            user_id = app.current_user_id()
            AND status IN ('pending', 'needs_information')
        )
        WITH CHECK (
            user_id = app.current_user_id()
            AND status IN ('pending', 'needs_information', 'withdrawn')
        )
    """)
    op.execute("""
        CREATE POLICY school_memberships_withdraw_own_pending
        ON identity.school_memberships
        FOR UPDATE
        USING (
            user_id = app.current_user_id()
            AND status = 'pending'
        )
        WITH CHECK (
            user_id = app.current_user_id()
            AND member_role IN ('teacher', 'student')
            AND status = 'revoked'
        )
    """)
    op.execute("""
        CREATE POLICY school_memberships_reapply_own
        ON identity.school_memberships
        FOR UPDATE
        USING (
            user_id = app.current_user_id()
            AND status IN ('rejected', 'revoked')
        )
        WITH CHECK (
            user_id = app.current_user_id()
            AND member_role IN ('teacher', 'student')
            AND status = 'pending'
        )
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
        REVOKE ALL ON FUNCTION
            identity.prevent_school_membership_identity_change() FROM PUBLIC;
        CREATE TRIGGER trg_school_membership_identity_immutable
        BEFORE UPDATE ON identity.school_memberships
        FOR EACH ROW
        EXECUTE FUNCTION identity.prevent_school_membership_identity_change();
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION identity.prevent_teacher_application_identity_change()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, identity
        AS $function$
        DECLARE
            actor_id uuid := app.current_user_id();
            actor_is_admin boolean;
            review_fields_changed boolean;
        BEGIN
            IF NEW.user_id IS DISTINCT FROM OLD.user_id
                OR NEW.application_type IS DISTINCT FROM OLD.application_type
                OR NEW.school_id IS DISTINCT FROM OLD.school_id
                OR NEW.school_name IS DISTINCT FROM OLD.school_name
                OR NEW.school_contact_email IS DISTINCT FROM OLD.school_contact_email
                OR NEW.school_website IS DISTINCT FROM OLD.school_website
                OR NEW.submitted_at IS DISTINCT FROM OLD.submitted_at
                OR NEW.created_at IS DISTINCT FROM OLD.created_at
            THEN
                RAISE EXCEPTION 'Teacher application identity is immutable'
                    USING ERRCODE = '42501';
            END IF;

            SELECT EXISTS (
                SELECT 1
                FROM identity.user_roles AS user_role
                WHERE user_role.user_id = actor_id
                  AND user_role.role_key = 'admin'
                  AND user_role.revoked_at IS NULL
            ) INTO actor_is_admin;

            IF NOT actor_is_admin THEN
                IF actor_id IS DISTINCT FROM OLD.user_id THEN
                    RAISE EXCEPTION
                        'Only the applicant or an administrator can update a teacher application'
                        USING ERRCODE = '42501';
                END IF;

                review_fields_changed :=
                    NEW.reviewed_by IS DISTINCT FROM OLD.reviewed_by
                    OR NEW.reviewed_at IS DISTINCT FROM OLD.reviewed_at
                    OR NEW.review_note IS DISTINCT FROM OLD.review_note;

                IF review_fields_changed AND NOT (
                    OLD.status = 'needs_information'
                    AND NEW.status = 'pending'
                    AND NEW.reviewed_by IS NULL
                    AND NEW.reviewed_at IS NULL
                    AND NEW.review_note IS NULL
                )
                THEN
                    RAISE EXCEPTION 'Applicants cannot change teacher application review metadata'
                        USING ERRCODE = '42501';
                END IF;

                IF NEW.status IS DISTINCT FROM OLD.status
                    AND NOT (
                        (
                            OLD.status IN ('pending', 'needs_information')
                            AND NEW.status = 'withdrawn'
                        )
                        OR (
                            OLD.status = 'needs_information'
                            AND NEW.status = 'pending'
                            AND NEW.reviewed_by IS NULL
                            AND NEW.reviewed_at IS NULL
                            AND NEW.review_note IS NULL
                        )
                    )
                THEN
                    RAISE EXCEPTION 'Invalid self-service teacher application transition'
                        USING ERRCODE = '42501';
                END IF;
            END IF;

            RETURN NEW;
        END;
        $function$;
        REVOKE ALL ON FUNCTION
            identity.prevent_teacher_application_identity_change() FROM PUBLIC;
        CREATE TRIGGER trg_teacher_application_identity_immutable
        BEFORE UPDATE ON identity.teacher_applications
        FOR EACH ROW
        EXECUTE FUNCTION identity.prevent_teacher_application_identity_change();
    """)


def downgrade() -> None:
    op.execute(
        "DROP TRIGGER IF EXISTS trg_teacher_application_identity_immutable "
        "ON identity.teacher_applications"
    )
    op.execute(
        "DROP TRIGGER IF EXISTS trg_school_membership_identity_immutable "
        "ON identity.school_memberships"
    )
    op.execute("DROP FUNCTION IF EXISTS identity.prevent_teacher_application_identity_change()")
    op.execute("DROP FUNCTION IF EXISTS identity.prevent_school_membership_identity_change()")
    op.execute(
        "DROP POLICY IF EXISTS school_memberships_reapply_own ON identity.school_memberships"
    )
    op.execute(
        "DROP POLICY IF EXISTS school_memberships_withdraw_own_pending "
        "ON identity.school_memberships"
    )
    op.execute(
        "DROP POLICY IF EXISTS teacher_applications_edit_pending_own "
        "ON identity.teacher_applications"
    )
    op.execute("""
        CREATE POLICY teacher_applications_edit_pending_own
        ON identity.teacher_applications
        FOR UPDATE
        USING (
            user_id = app.current_user_id()
            AND status IN ('pending', 'needs_information')
        )
        WITH CHECK (
            user_id = app.current_user_id()
            AND status IN ('pending', 'needs_information')
        )
    """)
