"""Add task-based AI routing policies and modality-specific price rates.

Revision ID: 0024_ai_task_routing_policies
Revises: 0023_ai_usage_billing_foundation
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0024_ai_task_routing_policies"
down_revision: str | Sequence[str] | None = "0023_ai_usage_billing_foundation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ADMIN_CHECK = """
EXISTS (
    SELECT 1
    FROM identity.user_roles AS user_role
    WHERE user_role.user_id = app.current_user_id()
      AND user_role.role_key = 'admin'
      AND user_role.revoked_at IS NULL
)
"""


def upgrade() -> None:
    op.create_check_constraint(
        "ck_ai_model_catalog_supported_provider",
        "ai_model_catalog",
        "provider_key IN ('gemini', 'openai', 'anthropic', 'groq')",
        schema="commerce",
    )
    op.create_check_constraint(
        "ck_ai_model_catalog_context_window_positive",
        "ai_model_catalog",
        "context_window_tokens IS NULL OR context_window_tokens > 0",
        schema="commerce",
    )
    op.create_check_constraint(
        "ck_ai_model_catalog_max_output_positive",
        "ai_model_catalog",
        "max_output_tokens IS NULL OR max_output_tokens > 0",
        schema="commerce",
    )
    op.create_check_constraint(
        "ck_ai_model_catalog_routing_priority_nonnegative",
        "ai_model_catalog",
        "routing_priority >= 0",
        schema="commerce",
    )
    op.create_check_constraint(
        "ck_ai_model_catalog_supported_tasks_array",
        "ai_model_catalog",
        "jsonb_typeof(supported_tasks) = 'array'",
        schema="commerce",
    )

    for column_name in (
        "cached_input_usd_per_million",
        "reasoning_usd_per_million",
        "cache_write_usd_per_million",
    ):
        op.alter_column(
            "ai_model_price_versions",
            column_name,
            existing_type=sa.Numeric(20, 10),
            nullable=True,
            server_default=None,
            schema="commerce",
        )

    op.add_column(
        "ai_model_price_versions",
        sa.Column("audio_input_usd_per_minute", sa.Numeric(20, 10), nullable=True),
        schema="commerce",
    )
    op.add_column(
        "ai_model_price_versions",
        sa.Column("audio_output_usd_per_minute", sa.Numeric(20, 10), nullable=True),
        schema="commerce",
    )
    op.add_column(
        "ai_model_price_versions",
        sa.Column("audio_input_credits_per_minute", sa.Numeric(20, 6), nullable=True),
        schema="commerce",
    )
    op.add_column(
        "ai_model_price_versions",
        sa.Column("audio_output_credits_per_minute", sa.Numeric(20, 6), nullable=True),
        schema="commerce",
    )
    op.create_check_constraint(
        "ck_ai_model_price_versions_audio_input_price_nonnegative",
        "ai_model_price_versions",
        "audio_input_usd_per_minute IS NULL OR audio_input_usd_per_minute >= 0",
        schema="commerce",
    )
    op.create_check_constraint(
        "ck_ai_model_price_versions_audio_output_price_nonnegative",
        "ai_model_price_versions",
        "audio_output_usd_per_minute IS NULL OR audio_output_usd_per_minute >= 0",
        schema="commerce",
    )
    op.create_check_constraint(
        "ck_ai_model_price_versions_audio_input_credits_nonnegative",
        "ai_model_price_versions",
        "audio_input_credits_per_minute IS NULL OR audio_input_credits_per_minute >= 0",
        schema="commerce",
    )
    op.create_check_constraint(
        "ck_ai_model_price_versions_audio_output_credits_nonnegative",
        "ai_model_price_versions",
        "audio_output_credits_per_minute IS NULL OR audio_output_credits_per_minute >= 0",
        schema="commerce",
    )

    # Compare the complete row except effective_to so future price columns remain immutable.
    op.execute("""
        CREATE OR REPLACE FUNCTION commerce.protect_ai_model_price_history()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, commerce
        AS $function$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'AI model price history cannot be deleted'
                    USING ERRCODE = '42501';
            END IF;

            IF (to_jsonb(OLD) - 'effective_to') IS DISTINCT FROM
               (to_jsonb(NEW) - 'effective_to')
                OR OLD.effective_to IS NOT NULL
                OR NEW.effective_to IS NULL
                OR NEW.effective_to <= OLD.effective_from
            THEN
                RAISE EXCEPTION 'AI model price versions are immutable'
                    USING ERRCODE = '42501';
            END IF;
            RETURN NEW;
        END;
        $function$
    """)

    op.create_table(
        "ai_task_routing_policies",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            nullable=False,
        ),
        sa.Column("task_type", sa.String(length=64), nullable=False),
        sa.Column("plan_key", sa.String(length=64), nullable=False, server_default="*"),
        sa.Column(
            "primary_model_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("commerce.ai_model_catalog.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "fallback_model_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("allow_fallback", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("max_input_tokens", sa.Integer(), nullable=True),
        sa.Column("max_output_tokens", sa.Integer(), nullable=True),
        sa.Column("max_operation_cost_usd", sa.Numeric(20, 10), nullable=True),
        sa.Column("max_operation_credits", sa.BigInteger(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "task_type",
            "plan_key",
            name="uq_ai_task_routing_policy_task_plan",
        ),
        sa.CheckConstraint("version > 0", name="ck_ai_task_routing_policies_version_positive"),
        sa.CheckConstraint(
            "max_input_tokens IS NULL OR max_input_tokens > 0",
            name="ck_ai_task_routing_policies_input_tokens_positive",
        ),
        sa.CheckConstraint(
            "max_output_tokens IS NULL OR max_output_tokens > 0",
            name="ck_ai_task_routing_policies_output_tokens_positive",
        ),
        sa.CheckConstraint(
            "max_operation_cost_usd IS NULL OR max_operation_cost_usd >= 0",
            name="ck_ai_task_routing_policies_cost_nonnegative",
        ),
        sa.CheckConstraint(
            "max_operation_credits IS NULL OR max_operation_credits >= 0",
            name="ck_ai_task_routing_policies_credits_nonnegative",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(fallback_model_ids) = 'array'",
            name="ck_ai_task_routing_policies_fallbacks_array",
        ),
        sa.CheckConstraint(
            "task_type IN ("
            "'chat', 'quiz_generation', 'study_plan_generation', 'thread_title', "
            "'rag_query_embedding', 'quiz_rag_embedding', 'note_embedding', "
            "'global_resource_embedding', 'audio_transcription')",
            name="ck_ai_task_routing_policies_supported_task",
        ),
        schema="commerce",
    )
    op.create_index(
        "ix_ai_task_routing_policy_task_plan_enabled",
        "ai_task_routing_policies",
        ["task_type", "plan_key", "enabled"],
        schema="commerce",
    )

    op.execute("ALTER TABLE commerce.ai_task_routing_policies ENABLE ROW LEVEL SECURITY")
    op.execute(f"""
        CREATE POLICY ai_task_routing_policies_runtime_read
        ON commerce.ai_task_routing_policies
        FOR SELECT USING (enabled = true)
    """)
    op.execute(f"""
        CREATE POLICY ai_task_routing_policies_admin_read
        ON commerce.ai_task_routing_policies
        FOR SELECT USING ({_ADMIN_CHECK})
    """)
    op.execute(f"""
        CREATE POLICY ai_task_routing_policies_admin_write
        ON commerce.ai_task_routing_policies
        FOR ALL USING ({_ADMIN_CHECK})
        WITH CHECK ({_ADMIN_CHECK})
    """)
    op.execute(
        "GRANT SELECT, INSERT, UPDATE ON commerce.ai_task_routing_policies TO gilani_runtime",
    )


def downgrade() -> None:
    op.drop_table("ai_task_routing_policies", schema="commerce")
    op.execute("""
        UPDATE commerce.ai_model_price_versions
        SET cached_input_usd_per_million = COALESCE(cached_input_usd_per_million, 0),
            reasoning_usd_per_million = COALESCE(reasoning_usd_per_million, 0),
            cache_write_usd_per_million = COALESCE(cache_write_usd_per_million, 0)
    """)
    for column_name in (
        "cached_input_usd_per_million",
        "reasoning_usd_per_million",
        "cache_write_usd_per_million",
    ):
        op.alter_column(
            "ai_model_price_versions",
            column_name,
            existing_type=sa.Numeric(20, 10),
            nullable=False,
            server_default="0",
            schema="commerce",
        )
    op.drop_constraint(
        "ck_ai_model_price_versions_audio_output_credits_nonnegative",
        "ai_model_price_versions",
        schema="commerce",
        type_="check",
    )
    op.drop_constraint(
        "ck_ai_model_price_versions_audio_input_credits_nonnegative",
        "ai_model_price_versions",
        schema="commerce",
        type_="check",
    )
    op.drop_constraint(
        "ck_ai_model_price_versions_audio_output_price_nonnegative",
        "ai_model_price_versions",
        schema="commerce",
        type_="check",
    )
    op.drop_constraint(
        "ck_ai_model_price_versions_audio_input_price_nonnegative",
        "ai_model_price_versions",
        schema="commerce",
        type_="check",
    )
    op.drop_column("ai_model_price_versions", "audio_output_credits_per_minute", schema="commerce")
    op.drop_column("ai_model_price_versions", "audio_input_credits_per_minute", schema="commerce")
    op.drop_column("ai_model_price_versions", "audio_output_usd_per_minute", schema="commerce")
    op.drop_column("ai_model_price_versions", "audio_input_usd_per_minute", schema="commerce")
    op.drop_constraint(
        "ck_ai_model_catalog_supported_tasks_array",
        "ai_model_catalog",
        schema="commerce",
        type_="check",
    )
    op.drop_constraint(
        "ck_ai_model_catalog_routing_priority_nonnegative",
        "ai_model_catalog",
        schema="commerce",
        type_="check",
    )
    op.drop_constraint(
        "ck_ai_model_catalog_max_output_positive",
        "ai_model_catalog",
        schema="commerce",
        type_="check",
    )
    op.drop_constraint(
        "ck_ai_model_catalog_context_window_positive",
        "ai_model_catalog",
        schema="commerce",
        type_="check",
    )
    op.drop_constraint(
        "ck_ai_model_catalog_supported_provider",
        "ai_model_catalog",
        schema="commerce",
        type_="check",
    )
