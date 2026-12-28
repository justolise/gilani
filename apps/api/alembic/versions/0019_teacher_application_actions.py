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
            AND status = 'pending'
        )
    """)


def downgrade() -> None:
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
