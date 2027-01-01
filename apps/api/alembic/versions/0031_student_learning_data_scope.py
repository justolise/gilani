"""Scope learner messages and child learning records to their parent owners.

Revision ID: 0031_student_learning_data_scope
Revises: 0030_escalation_insert_scope
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0031_student_learning_data_scope"
down_revision: str | Sequence[str] | None = "0030_escalation_insert_scope"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        -- A row's user_id alone is not enough: every message must belong to
        -- a conversation owned by that same user. Students may create user
        -- messages; assistant messages are server-owned chat workflow writes.
        DROP POLICY IF EXISTS messages_owner_isolation ON learning.messages;

        CREATE POLICY messages_owner_select
        ON learning.messages
        FOR SELECT
        USING (
            user_id = app.current_user_id()
            AND EXISTS (
                SELECT 1
                FROM learning.conversations AS conversation
                WHERE conversation.id = messages.conversation_id
                  AND conversation.user_id = app.current_user_id()
            )
        );

        CREATE POLICY messages_owner_insert
        ON learning.messages
        FOR INSERT
        WITH CHECK (
            user_id = app.current_user_id()
            AND role = 'user'
            AND status = 'complete'
            AND (usage IS NULL OR usage = 'null'::jsonb)
            AND EXISTS (
                SELECT 1
                FROM learning.conversations AS conversation
                WHERE conversation.id = messages.conversation_id
                  AND conversation.user_id = app.current_user_id()
            )
        );

        CREATE POLICY messages_chat_completion_insert
        ON learning.messages
        FOR INSERT
        WITH CHECK (
            user_id = app.current_user_id()
            AND role = 'assistant'
            AND current_setting('app.service_context', true) = 'chat_completion'
            AND EXISTS (
                SELECT 1
                FROM learning.conversations AS conversation
                WHERE conversation.id = messages.conversation_id
                  AND conversation.user_id = app.current_user_id()
            )
        );

        CREATE POLICY messages_owner_update
        ON learning.messages
        FOR UPDATE
        USING (
            user_id = app.current_user_id()
            AND EXISTS (
                SELECT 1
                FROM learning.conversations AS conversation
                WHERE conversation.id = messages.conversation_id
                  AND conversation.user_id = app.current_user_id()
            )
            AND (
                role = 'user'
                OR (
                    role = 'assistant'
                    AND current_setting('app.service_context', true) = 'chat_completion'
                )
            )
        )
        WITH CHECK (
            user_id = app.current_user_id()
            AND EXISTS (
                SELECT 1
                FROM learning.conversations AS conversation
                WHERE conversation.id = messages.conversation_id
                  AND conversation.user_id = app.current_user_id()
            )
            AND (
                (role = 'user' AND status = 'complete' AND (usage IS NULL OR usage = 'null'::jsonb))
                OR (
                    role = 'assistant'
                    AND current_setting('app.service_context', true) = 'chat_completion'
                )
            )
        );

        CREATE POLICY messages_owner_delete
        ON learning.messages
        FOR DELETE
        USING (
            user_id = app.current_user_id()
            AND EXISTS (
                SELECT 1
                FROM learning.conversations AS conversation
                WHERE conversation.id = messages.conversation_id
                  AND conversation.user_id = app.current_user_id()
            )
        );

        -- Feedback must target an assistant message in the learner's own thread.
        DROP POLICY IF EXISTS message_feedback_owner_isolation
            ON learning.message_feedback;

        CREATE POLICY message_feedback_owner_select
        ON learning.message_feedback
        FOR SELECT
        USING (
            user_id = app.current_user_id()
            AND EXISTS (
                SELECT 1
                FROM learning.messages AS message
                WHERE message.id = message_feedback.message_id
                  AND message.user_id = app.current_user_id()
                  AND message.role = 'assistant'
            )
        );

        CREATE POLICY message_feedback_owner_insert
        ON learning.message_feedback
        FOR INSERT
        WITH CHECK (
            user_id = app.current_user_id()
            AND EXISTS (
                SELECT 1
                FROM learning.messages AS message
                WHERE message.id = message_feedback.message_id
                  AND message.user_id = app.current_user_id()
                  AND message.role = 'assistant'
            )
        );

        CREATE POLICY message_feedback_owner_update
        ON learning.message_feedback
        FOR UPDATE
        USING (
            user_id = app.current_user_id()
            AND EXISTS (
                SELECT 1
                FROM learning.messages AS message
                WHERE message.id = message_feedback.message_id
                  AND message.user_id = app.current_user_id()
                  AND message.role = 'assistant'
            )
        )
        WITH CHECK (
            user_id = app.current_user_id()
            AND EXISTS (
                SELECT 1
                FROM learning.messages AS message
                WHERE message.id = message_feedback.message_id
                  AND message.user_id = app.current_user_id()
                  AND message.role = 'assistant'
            )
        );

        CREATE POLICY message_feedback_owner_delete
        ON learning.message_feedback
        FOR DELETE
        USING (
            user_id = app.current_user_id()
            AND EXISTS (
                SELECT 1
                FROM learning.messages AS message
                WHERE message.id = message_feedback.message_id
                  AND message.user_id = app.current_user_id()
                  AND message.role = 'assistant'
            )
        );

        -- Attempts must reference a quiz belonging to the same learner.
        DROP POLICY IF EXISTS quiz_attempts_owner_isolation
            ON learning.quiz_attempts;

        CREATE POLICY quiz_attempts_owner_select
        ON learning.quiz_attempts
        FOR SELECT
        USING (
            user_id = app.current_user_id()
            AND EXISTS (
                SELECT 1
                FROM learning.quizzes AS quiz
                WHERE quiz.id = quiz_attempts.quiz_id
                  AND quiz.user_id = app.current_user_id()
            )
        );

        CREATE POLICY quiz_attempts_owner_insert
        ON learning.quiz_attempts
        FOR INSERT
        WITH CHECK (
            user_id = app.current_user_id()
            AND EXISTS (
                SELECT 1
                FROM learning.quizzes AS quiz
                WHERE quiz.id = quiz_attempts.quiz_id
                  AND quiz.user_id = app.current_user_id()
            )
        );

        CREATE POLICY quiz_attempts_owner_update
        ON learning.quiz_attempts
        FOR UPDATE
        USING (
            user_id = app.current_user_id()
            AND EXISTS (
                SELECT 1
                FROM learning.quizzes AS quiz
                WHERE quiz.id = quiz_attempts.quiz_id
                  AND quiz.user_id = app.current_user_id()
            )
        )
        WITH CHECK (
            user_id = app.current_user_id()
            AND EXISTS (
                SELECT 1
                FROM learning.quizzes AS quiz
                WHERE quiz.id = quiz_attempts.quiz_id
                  AND quiz.user_id = app.current_user_id()
            )
        );

        CREATE POLICY quiz_attempts_owner_delete
        ON learning.quiz_attempts
        FOR DELETE
        USING (
            user_id = app.current_user_id()
            AND EXISTS (
                SELECT 1
                FROM learning.quizzes AS quiz
                WHERE quiz.id = quiz_attempts.quiz_id
                  AND quiz.user_id = app.current_user_id()
            )
        );

        -- Study-plan items must remain under a plan owned by the same learner.
        DROP POLICY IF EXISTS study_plan_items_owner_isolation
            ON learning.study_plan_items;

        CREATE POLICY study_plan_items_owner_select
        ON learning.study_plan_items
        FOR SELECT
        USING (
            user_id = app.current_user_id()
            AND EXISTS (
                SELECT 1
                FROM learning.study_plans AS plan
                WHERE plan.id = study_plan_items.study_plan_id
                  AND plan.user_id = app.current_user_id()
            )
        );

        CREATE POLICY study_plan_items_owner_insert
        ON learning.study_plan_items
        FOR INSERT
        WITH CHECK (
            user_id = app.current_user_id()
            AND EXISTS (
                SELECT 1
                FROM learning.study_plans AS plan
                WHERE plan.id = study_plan_items.study_plan_id
                  AND plan.user_id = app.current_user_id()
            )
        );

        CREATE POLICY study_plan_items_owner_update
        ON learning.study_plan_items
        FOR UPDATE
        USING (
            user_id = app.current_user_id()
            AND EXISTS (
                SELECT 1
                FROM learning.study_plans AS plan
                WHERE plan.id = study_plan_items.study_plan_id
                  AND plan.user_id = app.current_user_id()
            )
        )
        WITH CHECK (
            user_id = app.current_user_id()
            AND EXISTS (
                SELECT 1
                FROM learning.study_plans AS plan
                WHERE plan.id = study_plan_items.study_plan_id
                  AND plan.user_id = app.current_user_id()
            )
        );

        CREATE POLICY study_plan_items_owner_delete
        ON learning.study_plan_items
        FOR DELETE
        USING (
            user_id = app.current_user_id()
            AND EXISTS (
                SELECT 1
                FROM learning.study_plans AS plan
                WHERE plan.id = study_plan_items.study_plan_id
                  AND plan.user_id = app.current_user_id()
            )
        );
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP POLICY IF EXISTS messages_owner_select ON learning.messages;
        DROP POLICY IF EXISTS messages_owner_insert ON learning.messages;
        DROP POLICY IF EXISTS messages_chat_completion_insert ON learning.messages;
        DROP POLICY IF EXISTS messages_owner_update ON learning.messages;
        DROP POLICY IF EXISTS messages_owner_delete ON learning.messages;

        CREATE POLICY messages_owner_isolation
        ON learning.messages
        FOR ALL
        USING (user_id = app.current_user_id())
        WITH CHECK (user_id = app.current_user_id());

        DROP POLICY IF EXISTS message_feedback_owner_select
            ON learning.message_feedback;
        DROP POLICY IF EXISTS message_feedback_owner_insert
            ON learning.message_feedback;
        DROP POLICY IF EXISTS message_feedback_owner_update
            ON learning.message_feedback;
        DROP POLICY IF EXISTS message_feedback_owner_delete
            ON learning.message_feedback;

        CREATE POLICY message_feedback_owner_isolation
        ON learning.message_feedback
        FOR ALL
        USING (user_id = app.current_user_id())
        WITH CHECK (user_id = app.current_user_id());

        DROP POLICY IF EXISTS quiz_attempts_owner_select
            ON learning.quiz_attempts;
        DROP POLICY IF EXISTS quiz_attempts_owner_insert
            ON learning.quiz_attempts;
        DROP POLICY IF EXISTS quiz_attempts_owner_update
            ON learning.quiz_attempts;
        DROP POLICY IF EXISTS quiz_attempts_owner_delete
            ON learning.quiz_attempts;

        CREATE POLICY quiz_attempts_owner_isolation
        ON learning.quiz_attempts
        FOR ALL
        USING (user_id = app.current_user_id())
        WITH CHECK (user_id = app.current_user_id());

        DROP POLICY IF EXISTS study_plan_items_owner_select
            ON learning.study_plan_items;
        DROP POLICY IF EXISTS study_plan_items_owner_insert
            ON learning.study_plan_items;
        DROP POLICY IF EXISTS study_plan_items_owner_update
            ON learning.study_plan_items;
        DROP POLICY IF EXISTS study_plan_items_owner_delete
            ON learning.study_plan_items;

        CREATE POLICY study_plan_items_owner_isolation
        ON learning.study_plan_items
        FOR ALL
        USING (user_id = app.current_user_id())
        WITH CHECK (user_id = app.current_user_id());
        """
    )
