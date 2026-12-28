"""Restrict teacher roster reads to the scoped roster function.

Revision ID: 0022_restrict_school_membership_roster_policy
Revises: 0021_student_school_membership
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0022_restrict_school_membership_roster_policy"
down_revision: str | Sequence[str] | None = "0021_student_school_membership"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
        DROP POLICY IF EXISTS school_memberships_teacher_roster_read
        ON identity.school_memberships
    """)


def downgrade() -> None:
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
