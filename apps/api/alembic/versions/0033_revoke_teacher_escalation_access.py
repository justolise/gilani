"""Remove teacher access to escalation history when a relationship ends.

Revision ID: 0033_revoke_teacher_escalation_access
Revises: 0032_active_account_rls
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0033_revoke_teacher_escalation_access"
down_revision: str | Sequence[str] | None = "0032_active_account_rls"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Escalations are retained for the student and administrators. Ending the
    # teacher relationship removes the teacher as reviewer, which immediately
    # closes the RLS path to the escalation, its conversation, and its messages.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION
            identity.clear_escalation_reviewer_on_assignment_revocation()
        RETURNS trigger
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, identity, learning
        SET row_security = off
        AS $function$
        BEGIN
            IF OLD.status IS DISTINCT FROM 'revoked'
                AND NEW.status = 'revoked'
            THEN
                UPDATE learning.escalations
                SET
                    reviewer_id = NULL,
                    updated_at = pg_catalog.clock_timestamp()
                WHERE user_id = NEW.student_id
                  AND reviewer_id = NEW.teacher_id;
            END IF;

            RETURN NEW;
        END;
        $function$;

        REVOKE ALL ON FUNCTION
            identity.clear_escalation_reviewer_on_assignment_revocation()
            FROM PUBLIC;

        DROP TRIGGER IF EXISTS
            trg_clear_escalation_reviewer_on_assignment_revocation
            ON identity.teacher_student_assignments;

        CREATE TRIGGER
            trg_clear_escalation_reviewer_on_assignment_revocation
        AFTER UPDATE OF status ON identity.teacher_student_assignments
        FOR EACH ROW
        EXECUTE FUNCTION
            identity.clear_escalation_reviewer_on_assignment_revocation();
        """
    )


def downgrade() -> None:
    # Do not restore reviewer assignments automatically: doing so could
    # resurrect access that was intentionally revoked.
    op.execute(
        """
        DROP TRIGGER IF EXISTS
            trg_clear_escalation_reviewer_on_assignment_revocation
            ON identity.teacher_student_assignments;

        DROP FUNCTION IF EXISTS
            identity.clear_escalation_reviewer_on_assignment_revocation();
        """
    )
