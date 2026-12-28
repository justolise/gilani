"""Scope teacher escalation notifications to the current learner relationship.

Revision ID: 0035_teacher_notification_scope
Revises: 0034_teacher_revoke_boundary
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0035_teacher_notification_scope"
down_revision: str | Sequence[str] | None = "0034_teacher_revoke_boundary"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE communications.notifications
            ADD COLUMN student_id uuid NULL;

        ALTER TABLE communications.notifications
            ADD CONSTRAINT fk_notifications_student_id_users
            FOREIGN KEY (student_id)
            REFERENCES identity.users(id)
            ON DELETE SET NULL;

        CREATE INDEX ix_notifications_student_id
            ON communications.notifications(student_id);

        -- A teacher's escalation inbox entry is a derived copy of learner
        -- information. Keep it visible only while the live relationship is
        -- valid. Administrators retain their independent access. Older
        -- escalation notifications lack a student reference, so hide those
        -- from accounts with teacher-role history rather than leak them.
        DROP POLICY IF EXISTS notifications_owner_select
            ON communications.notifications;

        CREATE POLICY notifications_owner_select
        ON communications.notifications
        FOR SELECT
        USING (
            user_id = app.current_user_id()
            AND (
                (
                    student_id IS NOT NULL
                    AND (
                        identity.is_active_administrator(app.current_user_id())
                        OR identity.teacher_can_review_student(
                            app.current_user_id(), student_id
                        )
                    )
                )
                OR (
                    student_id IS NULL
                    AND (
                        type <> 'escalation'
                        OR identity.is_active_administrator(app.current_user_id())
                        OR NOT EXISTS (
                            SELECT 1
                            FROM identity.user_roles AS historical_teacher_role
                            WHERE historical_teacher_role.user_id = app.current_user_id()
                              AND historical_teacher_role.role_key = 'teacher'
                        )
                    )
                )
            )
        );
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP POLICY IF EXISTS notifications_owner_select
            ON communications.notifications;

        CREATE POLICY notifications_owner_select
        ON communications.notifications
        FOR SELECT
        USING (user_id = app.current_user_id());

        DROP INDEX IF EXISTS communications.ix_notifications_student_id;
        ALTER TABLE communications.notifications
            DROP CONSTRAINT IF EXISTS fk_notifications_student_id_users;
        ALTER TABLE communications.notifications
            DROP COLUMN IF EXISTS student_id;
        """
    )
