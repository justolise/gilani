"""Apply current teaching scope to direct learner-profile reads.

Revision ID: 0027_teacher_profile_scope
Revises: 0026_role_notifications
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0027_teacher_profile_scope"
down_revision: str | Sequence[str] | None = "0026_role_notifications"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        DROP POLICY IF EXISTS teacher_assigned_profile_read ON identity.user_profiles;
        CREATE POLICY teacher_assigned_profile_read
        ON identity.user_profiles
        FOR SELECT
        USING (
            EXISTS (
                SELECT 1
                FROM identity.user_roles AS teacher_role
                WHERE teacher_role.user_id = app.current_user_id()
                  AND teacher_role.role_key = 'teacher'
                  AND teacher_role.revoked_at IS NULL
            )
            AND identity.teacher_can_review_student(
                app.current_user_id(), user_profiles.user_id
            )
            AND (
                EXISTS (
                    SELECT 1
                    FROM identity.teacher_student_assignments AS assignment
                    WHERE assignment.teacher_id = app.current_user_id()
                      AND assignment.student_id = user_profiles.user_id
                      AND assignment.status = 'active'
                )
                OR EXISTS (
                    SELECT 1
                    FROM learning.escalations AS escalation
                    WHERE escalation.user_id = user_profiles.user_id
                      AND escalation.reviewer_id = app.current_user_id()
                      AND escalation.status IN ('open', 'in_review', 'resolved', 'closed')
                )
            )
        );
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP POLICY IF EXISTS teacher_assigned_profile_read ON identity.user_profiles;
        CREATE POLICY teacher_assigned_profile_read
        ON identity.user_profiles
        FOR SELECT
        USING (
            EXISTS (
                SELECT 1
                FROM identity.user_roles AS teacher_role
                WHERE teacher_role.user_id = app.current_user_id()
                  AND teacher_role.role_key = 'teacher'
                  AND teacher_role.revoked_at IS NULL
            )
            AND EXISTS (
                SELECT 1
                FROM identity.teacher_profiles AS teacher_profile
                WHERE teacher_profile.user_id = app.current_user_id()
                  AND teacher_profile.verification_status = 'verified'
            )
            AND (
                EXISTS (
                    SELECT 1
                    FROM identity.teacher_student_assignments AS assignment
                    WHERE assignment.teacher_id = app.current_user_id()
                      AND assignment.student_id = user_profiles.user_id
                      AND assignment.status = 'active'
                )
                OR EXISTS (
                    SELECT 1
                    FROM learning.escalations AS escalation
                    WHERE escalation.user_id = user_profiles.user_id
                      AND escalation.reviewer_id = app.current_user_id()
                      AND escalation.status IN ('open', 'in_review', 'resolved', 'closed')
                )
            )
        );
        """
    )
