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
        BEGIN
            IF NEW.school_id IS DISTINCT FROM OLD.school_id
                OR NEW.user_id IS DISTINCT FROM OLD.user_id
            THEN
                RAISE EXCEPTION 'School membership identity is immutable'
                    USING ERRCODE = '42501';
            END IF;
            IF NEW.member_role IS DISTINCT FROM OLD.member_role
                AND NOT EXISTS (
                    SELECT 1
                    FROM identity.user_roles AS user_role
                    WHERE user_role.user_id = app.current_user_id()
                      AND user_role.role_key = 'admin'
                      AND user_role.revoked_at IS NULL
                )
            THEN
                RAISE EXCEPTION 'Only an administrator can change a school membership role'
                    USING ERRCODE = '42501';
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
        BEGIN
            IF NEW.user_id IS DISTINCT FROM OLD.user_id
                OR NEW.application_type IS DISTINCT FROM OLD.application_type
                OR NEW.school_id IS DISTINCT FROM OLD.school_id
            THEN
                RAISE EXCEPTION 'Teacher application identity is immutable'
                    USING ERRCODE = '42501';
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
    op.execute(
        "DROP FUNCTION IF EXISTS identity.prevent_teacher_application_identity_change()"
    )
    op.execute(
        "DROP FUNCTION IF EXISTS identity.prevent_school_membership_identity_change()"
    )
    op.execute(
        "DROP POLICY IF EXISTS school_memberships_reapply_own "
        "ON identity.school_memberships"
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
