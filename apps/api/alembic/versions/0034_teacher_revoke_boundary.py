"""Prevent historical teacher escalation access from returning after reinstatement.

Revision ID: 0034_teacher_revoke_boundary
Revises: 0033_assignment_escalation_scope
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0034_teacher_revoke_boundary"
down_revision: str | Sequence[str] | None = "0033_assignment_escalation_scope"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION identity.clear_teacher_escalations(
            p_teacher_id uuid,
            p_student_id uuid DEFAULT NULL
        )
        RETURNS void
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, identity, learning
        SET row_security = off
        AS $function$
        BEGIN
            -- Administrators retain their independent, administrator-wide
            -- escalation access even if their separate teacher role ends.
            IF identity.is_active_administrator(p_teacher_id) THEN
                RETURN;
            END IF;

            UPDATE learning.escalations
            SET
                reviewer_id = NULL,
                updated_at = pg_catalog.clock_timestamp()
            WHERE reviewer_id = p_teacher_id
              AND (p_student_id IS NULL OR user_id = p_student_id)
              AND NOT identity.teacher_can_review_student(p_teacher_id, user_id);
        END;
        $function$;

        REVOKE ALL ON FUNCTION
            identity.clear_teacher_escalations(uuid, uuid)
            FROM PUBLIC;

        -- Remove stale reviewer links already left by earlier revocation paths.
        -- Active administrators remain valid reviewers through the helper.
        UPDATE learning.escalations
        SET
            reviewer_id = NULL,
            updated_at = pg_catalog.clock_timestamp()
        WHERE reviewer_id IS NOT NULL
          AND NOT identity.teacher_can_review_student(reviewer_id, user_id);

        CREATE OR REPLACE FUNCTION
            identity.clear_escalations_after_school_membership_end()
        RETURNS trigger
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, identity, learning
        SET row_security = off
        AS $function$
        DECLARE
            teacher_record record;
        BEGIN
            IF OLD.status = 'active' AND NEW.status <> 'active' THEN
                IF OLD.member_role = 'teacher' THEN
                    PERFORM identity.clear_teacher_escalations(OLD.user_id, NULL);
                ELSIF OLD.member_role = 'student' THEN
                    FOR teacher_record IN
                        SELECT teacher_profile.user_id
                        FROM identity.teacher_profiles AS teacher_profile
                        WHERE teacher_profile.application_type = 'school'
                          AND teacher_profile.school_id = OLD.school_id
                    LOOP
                        PERFORM identity.clear_teacher_escalations(
                            teacher_record.user_id,
                            OLD.user_id
                        );
                    END LOOP;
                END IF;
            END IF;

            RETURN NEW;
        END;
        $function$;

        REVOKE ALL ON FUNCTION
            identity.clear_escalations_after_school_membership_end()
            FROM PUBLIC;

        CREATE TRIGGER trg_clear_escalations_after_school_membership_end
        AFTER UPDATE OF status ON identity.school_memberships
        FOR EACH ROW
        EXECUTE FUNCTION identity.clear_escalations_after_school_membership_end();

        CREATE OR REPLACE FUNCTION
            identity.clear_escalations_after_teacher_role_revocation()
        RETURNS trigger
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, identity, learning
        SET row_security = off
        AS $function$
        BEGIN
            IF OLD.role_key IN ('teacher', 'admin')
                AND OLD.revoked_at IS NULL
                AND (NEW.role_key IS DISTINCT FROM OLD.role_key OR NEW.revoked_at IS NOT NULL)
            THEN
                PERFORM identity.clear_teacher_escalations(NEW.user_id, NULL);
            END IF;

            RETURN NEW;
        END;
        $function$;

        REVOKE ALL ON FUNCTION
            identity.clear_escalations_after_teacher_role_revocation()
            FROM PUBLIC;

        CREATE TRIGGER trg_clear_escalations_after_teacher_role_revocation
        AFTER UPDATE OF role_key, revoked_at ON identity.user_roles
        FOR EACH ROW
        EXECUTE FUNCTION identity.clear_escalations_after_teacher_role_revocation();

        CREATE OR REPLACE FUNCTION
            identity.clear_escalations_after_teacher_profile_change()
        RETURNS trigger
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, identity, learning
        SET row_security = off
        AS $function$
        BEGIN
            IF OLD.verification_status = 'verified'
                AND (
                    NEW.verification_status <> 'verified'
                    OR NEW.school_id IS DISTINCT FROM OLD.school_id
                    OR NEW.application_type IS DISTINCT FROM OLD.application_type
                )
            THEN
                PERFORM identity.clear_teacher_escalations(NEW.user_id, NULL);
            END IF;

            RETURN NEW;
        END;
        $function$;

        REVOKE ALL ON FUNCTION
            identity.clear_escalations_after_teacher_profile_change()
            FROM PUBLIC;

        CREATE TRIGGER trg_clear_escalations_after_teacher_profile_change
        AFTER UPDATE OF verification_status, school_id, application_type
        ON identity.teacher_profiles
        FOR EACH ROW
        EXECUTE FUNCTION identity.clear_escalations_after_teacher_profile_change();

        CREATE OR REPLACE FUNCTION
            identity.clear_escalations_after_school_verification_end()
        RETURNS trigger
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, identity, learning
        SET row_security = off
        AS $function$
        DECLARE
            teacher_record record;
        BEGIN
            IF OLD.status = 'verified' AND NEW.status <> 'verified' THEN
                FOR teacher_record IN
                    SELECT teacher_profile.user_id
                    FROM identity.teacher_profiles AS teacher_profile
                    WHERE teacher_profile.application_type = 'school'
                      AND teacher_profile.school_id = OLD.id
                LOOP
                    PERFORM identity.clear_teacher_escalations(
                        teacher_record.user_id,
                        NULL
                    );
                END LOOP;
            END IF;

            RETURN NEW;
        END;
        $function$;

        REVOKE ALL ON FUNCTION
            identity.clear_escalations_after_school_verification_end()
            FROM PUBLIC;

        CREATE TRIGGER trg_clear_escalations_after_school_verification_end
        AFTER UPDATE OF status ON identity.schools
        FOR EACH ROW
        EXECUTE FUNCTION identity.clear_escalations_after_school_verification_end();
        """
    )


def downgrade() -> None:
    # Never restore historical reviewer assignments during downgrade.
    op.execute(
        """
        DROP TRIGGER IF EXISTS trg_clear_escalations_after_school_verification_end
            ON identity.schools;
        DROP FUNCTION IF EXISTS
            identity.clear_escalations_after_school_verification_end();

        DROP TRIGGER IF EXISTS trg_clear_escalations_after_teacher_profile_change
            ON identity.teacher_profiles;
        DROP FUNCTION IF EXISTS
            identity.clear_escalations_after_teacher_profile_change();

        DROP TRIGGER IF EXISTS trg_clear_escalations_after_teacher_role_revocation
            ON identity.user_roles;
        DROP FUNCTION IF EXISTS
            identity.clear_escalations_after_teacher_role_revocation();

        DROP TRIGGER IF EXISTS trg_clear_escalations_after_school_membership_end
            ON identity.school_memberships;
        DROP FUNCTION IF EXISTS
            identity.clear_escalations_after_school_membership_end();

        DROP FUNCTION IF EXISTS identity.clear_teacher_escalations(uuid, uuid);
        """
    )
