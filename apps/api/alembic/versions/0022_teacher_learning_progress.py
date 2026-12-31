"""Expose assignment-scoped, aggregate-only teacher learner progress.

Revision ID: 0022_teacher_learning_progress
Revises: 0021_student_school_membership
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0022_teacher_learning_progress"
down_revision: str | Sequence[str] | None = "0021_student_school_membership"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
        CREATE OR REPLACE FUNCTION identity.teacher_student_progress_summary(
            p_student_user_id uuid
        )
        RETURNS jsonb
        LANGUAGE plpgsql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, identity, learning
        SET row_security = off
        AS $function$
        DECLARE
            v_teacher_user_id uuid := app.current_user_id();
            v_school_id uuid;
            v_summary jsonb;
        BEGIN
            IF v_teacher_user_id IS NULL
                OR p_student_user_id IS NULL
                OR v_teacher_user_id = p_student_user_id
            THEN
                RETURN NULL;
            END IF;

            SELECT assignment.school_id
            INTO v_school_id
            FROM identity.teacher_student_assignments AS assignment
            JOIN identity.users AS teacher_user
              ON teacher_user.id = assignment.teacher_id
            JOIN identity.users AS student_user
              ON student_user.id = assignment.student_id
            JOIN identity.user_roles AS teacher_role
              ON teacher_role.user_id = assignment.teacher_id
             AND teacher_role.role_key = 'teacher'
             AND teacher_role.revoked_at IS NULL
            JOIN identity.user_roles AS student_role
              ON student_role.user_id = assignment.student_id
             AND student_role.role_key = 'student'
             AND student_role.revoked_at IS NULL
            JOIN identity.teacher_profiles AS teacher_profile
              ON teacher_profile.user_id = assignment.teacher_id
             AND teacher_profile.verification_status = 'verified'
            WHERE assignment.teacher_id = v_teacher_user_id
              AND assignment.student_id = p_student_user_id
              AND assignment.status = 'active'
              AND teacher_user.status = 'active'
              AND student_user.status = 'active'
              AND (
                    (
                        assignment.school_id IS NULL
                        AND teacher_profile.application_type = 'independent'
                        AND teacher_profile.school_id IS NULL
                    )
                    OR
                    (
                        assignment.school_id IS NOT NULL
                        AND teacher_profile.application_type = 'school'
                        AND teacher_profile.school_id = assignment.school_id
                        AND EXISTS (
                            SELECT 1
                            FROM identity.schools AS school
                            WHERE school.id = assignment.school_id
                              AND school.status = 'verified'
                        )
                        AND identity.has_active_school_membership(
                            assignment.school_id,
                            v_teacher_user_id,
                            'teacher'
                        )
                        AND identity.has_active_school_membership(
                            assignment.school_id,
                            p_student_user_id,
                            'student'
                        )
                    )
              )
            LIMIT 1;

            IF NOT FOUND THEN
                RETURN NULL;
            END IF;

            WITH quiz_stats AS (
                SELECT
                    COUNT(*)::integer AS attempts,
                    COALESCE(
                        ROUND(
                            (SUM(attempt.score)::numeric / NULLIF(SUM(attempt.total), 0)) * 100,
                            1
                        ),
                        0
                    ) AS average_accuracy,
                    MAX(attempt.created_at) AS last_activity
                FROM learning.quiz_attempts AS attempt
                JOIN learning.quizzes AS quiz
                  ON quiz.id = attempt.quiz_id
                WHERE attempt.user_id = p_student_user_id
                  AND quiz.user_id = p_student_user_id
            ),
            study_stats AS (
                SELECT
                    COUNT(*)::integer AS total,
                    COUNT(*) FILTER (WHERE item.completed)::integer AS completed,
                    COUNT(*) FILTER (
                        WHERE NOT item.completed
                          AND item.scheduled_date >= CURRENT_DATE
                    )::integer AS upcoming,
                    MAX(item.updated_at) AS last_activity
                FROM learning.study_plan_items AS item
                JOIN learning.study_plans AS plan
                  ON plan.id = item.study_plan_id
                WHERE item.user_id = p_student_user_id
                  AND plan.user_id = p_student_user_id
            )
            SELECT jsonb_build_object(
                'student_id', p_student_user_id,
                'quiz_attempts', quiz_stats.attempts,
                'quiz_average_accuracy_percent', quiz_stats.average_accuracy,
                'study_tasks_completed', study_stats.completed,
                'study_tasks_total', study_stats.total,
                'study_tasks_completion_percent',
                    CASE
                        WHEN study_stats.total = 0 THEN 0
                        ELSE ROUND(
                            (study_stats.completed::numeric / study_stats.total) * 100,
                            1
                        )
                    END,
                'upcoming_study_tasks', study_stats.upcoming,
                'last_activity_at', GREATEST(
                    quiz_stats.last_activity,
                    study_stats.last_activity
                )
            )
            INTO v_summary
            FROM quiz_stats
            CROSS JOIN study_stats;

            RETURN v_summary;
        END;
        $function$;

        REVOKE ALL ON FUNCTION
            identity.teacher_student_progress_summary(uuid) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION
            identity.teacher_student_progress_summary(uuid) TO gilani_runtime;
    """)


def downgrade() -> None:
    op.execute("""
        DROP FUNCTION IF EXISTS identity.teacher_student_progress_summary(uuid)
    """)
