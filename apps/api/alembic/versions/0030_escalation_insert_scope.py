"""Restrict student escalation writes to valid open workflow records.

Revision ID: 0030_escalation_insert_scope
Revises: 0029_teacher_roster_authority
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0030_escalation_insert_scope"
down_revision: str | Sequence[str] | None = "0029_teacher_roster_authority"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION identity.student_owns_conversation(
            p_conversation_id uuid,
            p_student_id uuid
        )
        RETURNS boolean
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, identity, learning
        SET row_security = off
        AS $function$
            SELECT EXISTS (
                SELECT 1
                FROM learning.conversations AS conversation
                WHERE conversation.id = p_conversation_id
                  AND conversation.user_id = p_student_id
            );
        $function$;
        REVOKE ALL ON FUNCTION
            identity.student_owns_conversation(uuid, uuid) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION
            identity.student_owns_conversation(uuid, uuid) TO gilani_runtime;

        DROP POLICY IF EXISTS escalations_owner_isolation ON learning.escalations;

        CREATE POLICY student_escalation_insert
        ON learning.escalations
        FOR INSERT
        WITH CHECK (
            user_id = app.current_user_id()
            AND status = 'open'
            AND resolved_at IS NULL
            AND EXISTS (
                SELECT 1
                FROM identity.users AS student
                JOIN identity.user_roles AS student_role
                  ON student_role.user_id = student.id
                 AND student_role.role_key = 'student'
                 AND student_role.revoked_at IS NULL
                WHERE student.id = app.current_user_id()
                  AND student.status = 'active'
            )
            AND identity.student_owns_conversation(
                conversation_id, app.current_user_id()
            )
            AND (
                reviewer_id IS NULL
                OR identity.teacher_can_review_student(reviewer_id, user_id)
            )
        );
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP POLICY IF EXISTS student_escalation_insert ON learning.escalations;

        CREATE POLICY escalations_owner_isolation
        ON learning.escalations
        USING (user_id = app.current_user_id())
        WITH CHECK (user_id = app.current_user_id());

        DROP FUNCTION IF EXISTS identity.student_owns_conversation(uuid, uuid);
        """
    )
