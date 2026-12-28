"""Add AI usage metering, model prices and credit reservation records.

Revision ID: 0023_ai_usage_billing_foundation
Revises: 0022_teacher_learning_progress
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# Keep Alembic DDL arguments and named constraints visually explicit.
# fmt: off

revision: str = "0023_ai_usage_billing_foundation"
down_revision: str | Sequence[str] | None = "0022_teacher_learning_progress"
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
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    wallet_columns = {
        column["name"] for column in inspector.get_columns("wallet_accounts", schema="commerce")
    }
    if "included_credits_remaining" not in wallet_columns:
        op.add_column(
            "wallet_accounts",
            sa.Column(
                "included_credits_remaining",
                sa.BigInteger(),
                nullable=False,
                server_default="0",
            ),
            schema="commerce",
        )
    if "included_period_start" not in wallet_columns:
        op.add_column(
            "wallet_accounts",
            sa.Column("included_period_start", sa.Date(), nullable=True),
            schema="commerce",
        )
    if "included_period_end" not in wallet_columns:
        op.add_column(
            "wallet_accounts",
            sa.Column("included_period_end", sa.Date(), nullable=True),
            schema="commerce",
        )

    op.create_table(
        "ai_model_catalog",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("provider_key", sa.String(40), nullable=False),
        sa.Column("model_key", sa.String(160), nullable=False),
        sa.Column("display_name", sa.String(160), nullable=False),
        sa.Column("supported_tasks", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("capabilities", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("context_window_tokens", sa.Integer(), nullable=True),
        sa.Column("max_output_tokens", sa.Integer(), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("routing_priority", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("metadata", postgresql.JSONB(), nullable=False, server_default="{}"),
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
        sa.UniqueConstraint("provider_key", "model_key", name="uq_ai_model_provider_model"),
        schema="commerce",
    )

    op.create_table(
        "ai_model_price_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "model_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("commerce.ai_model_catalog.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("input_usd_per_million", sa.Numeric(20, 10), nullable=False),
        sa.Column("output_usd_per_million", sa.Numeric(20, 10), nullable=False),
        sa.Column(
            "cached_input_usd_per_million",
            sa.Numeric(20, 10),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "reasoning_usd_per_million",
            sa.Numeric(20, 10),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "cache_write_usd_per_million",
            sa.Numeric(20, 10),
            nullable=False,
            server_default="0",
        ),
        sa.Column("input_credits_per_million", sa.Numeric(20, 6), nullable=True),
        sa.Column("output_credits_per_million", sa.Numeric(20, 6), nullable=True),
        sa.Column("cached_input_credits_per_million", sa.Numeric(20, 6), nullable=True),
        sa.Column("reasoning_credits_per_million", sa.Numeric(20, 6), nullable=True),
        sa.Column("cache_write_credits_per_million", sa.Numeric(20, 6), nullable=True),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_reference", sa.String(500), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("version > 0", name="ck_ai_model_price_versions_version_positive"),
        sa.CheckConstraint(
            "input_usd_per_million >= 0", name="ck_ai_model_price_versions_input_price_nonnegative"
        ),
        sa.CheckConstraint(
            "output_usd_per_million >= 0",
            name="ck_ai_model_price_versions_output_price_nonnegative",
        ),
        sa.CheckConstraint(
            "cached_input_usd_per_million >= 0",
            name="ck_ai_model_price_versions_cached_price_nonnegative",
        ),
        sa.CheckConstraint(
            "reasoning_usd_per_million >= 0",
            name="ck_ai_model_price_versions_reasoning_price_nonnegative",
        ),
        sa.CheckConstraint(
            "cache_write_usd_per_million >= 0",
            name="ck_ai_model_price_versions_cache_write_price_nonnegative",
        ),
        sa.CheckConstraint(
            "input_credits_per_million IS NULL OR input_credits_per_million >= 0",
            name="ck_ai_model_price_versions_input_credits_nonnegative",
        ),
        sa.CheckConstraint(
            "output_credits_per_million IS NULL OR output_credits_per_million >= 0",
            name="ck_ai_model_price_versions_output_credits_nonnegative",
        ),
        sa.CheckConstraint(
            "cached_input_credits_per_million IS NULL OR cached_input_credits_per_million >= 0",
            name="ck_ai_model_price_versions_cached_credits_nonnegative",
        ),
        sa.CheckConstraint(
            "reasoning_credits_per_million IS NULL OR reasoning_credits_per_million >= 0",
            name="ck_ai_model_price_versions_reasoning_credits_nonnegative",
        ),
        sa.CheckConstraint(
            "cache_write_credits_per_million IS NULL OR cache_write_credits_per_million >= 0",
            name="ck_ai_model_price_versions_cache_write_credits_nonnegative",
        ),
        sa.CheckConstraint(
            "effective_to IS NULL OR effective_to > effective_from",
            name="ck_ai_model_price_versions_valid_effective_range",
        ),
        sa.UniqueConstraint("model_id", "version", name="uq_ai_model_price_version"),
        schema="commerce",
    )
    op.create_index(
        "ix_ai_model_price_effective",
        "ai_model_price_versions",
        ["model_id", "effective_from", "effective_to"],
        schema="commerce",
    )
    op.create_index(
        "uq_ai_model_price_current",
        "ai_model_price_versions",
        ["model_id"],
        unique=True,
        schema="commerce",
        postgresql_where=sa.text("effective_to IS NULL"),
    )

    op.create_table(
        "plan_entitlements",
        sa.Column("plan_key", sa.String(64), primary_key=True),
        sa.Column("monthly_included_credits", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("max_operation_credits", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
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
        sa.CheckConstraint(
            "monthly_included_credits >= 0",
            name="ck_plan_entitlements_monthly_credits_nonnegative",
        ),
        sa.CheckConstraint(
            "max_operation_credits >= 0",
            name="ck_plan_entitlements_operation_cap_nonnegative",
        ),
        schema="commerce",
    )
    op.execute("""
        INSERT INTO commerce.plan_entitlements
            (plan_key, monthly_included_credits, max_operation_credits, enabled)
        VALUES ('free', 0, 0, true), ('pro', 0, 0, true)
        ON CONFLICT (plan_key) DO NOTHING
    """)

    op.create_table(
        "ai_usage_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("operation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("provider_call_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("identity.users.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("billing_scope", sa.String(16), nullable=False, server_default="user"),
        sa.Column("assistant_message_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("request_id", sa.String(128), nullable=True),
        sa.Column("task_type", sa.String(64), nullable=False),
        sa.Column("provider_key", sa.String(40), nullable=False),
        sa.Column("model_key", sa.String(160), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("usage_source", sa.String(24), nullable=False),
        sa.Column("input_tokens", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("output_tokens", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("cached_input_tokens", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("cache_write_input_tokens", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("reasoning_tokens", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("total_tokens", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("modality_usage", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("provider_usage", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("provider_cost_usd", sa.Numeric(20, 10), nullable=True),
        sa.Column("quoted_customer_charge_credits", sa.BigInteger(), nullable=True),
        sa.Column(
            "price_version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("commerce.ai_model_price_versions.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("routing_policy_version", sa.String(64), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.String(80), nullable=True),
        sa.Column("metadata", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "provider_call_index >= 0",
            name="ck_ai_usage_events_provider_call_index_nonnegative",
        ),
        sa.CheckConstraint(
            "billing_scope IN ('user', 'platform')",
            name="ck_ai_usage_events_valid_billing_scope",
        ),
        sa.CheckConstraint(
            "(billing_scope = 'user' AND user_id IS NOT NULL) OR "
            "(billing_scope = 'platform' AND user_id IS NULL)",
            name="ck_ai_usage_events_billing_scope_user_consistency",
        ),
        sa.CheckConstraint("input_tokens >= 0", name="ck_ai_usage_events_input_tokens_nonnegative"),
        sa.CheckConstraint(
            "output_tokens >= 0",
            name="ck_ai_usage_events_output_tokens_nonnegative",
        ),
        sa.CheckConstraint(
            "cached_input_tokens >= 0",
            name="ck_ai_usage_events_cached_input_tokens_nonnegative",
        ),
        sa.CheckConstraint(
            "cache_write_input_tokens >= 0",
            name="ck_ai_usage_events_cache_write_input_tokens_nonnegative",
        ),
        sa.CheckConstraint(
            "reasoning_tokens >= 0",
            name="ck_ai_usage_events_reasoning_tokens_nonnegative",
        ),
        sa.CheckConstraint("total_tokens >= 0", name="ck_ai_usage_events_total_tokens_nonnegative"),
        sa.CheckConstraint(
            "quoted_customer_charge_credits >= 0",
            name="ck_ai_usage_events_customer_charge_nonnegative",
        ),
        sa.CheckConstraint(
            "status IN ('completed', 'interrupted', 'failed', 'partial')",
            name="ck_ai_usage_events_valid_status",
        ),
        sa.CheckConstraint(
            "usage_source IN ('provider', 'provider_total_only', 'estimated', 'unknown')",
            name="ck_ai_usage_events_valid_usage_source",
        ),
        sa.UniqueConstraint(
            "operation_id",
            "provider_call_index",
            name="uq_ai_usage_operation_call",
        ),
        schema="commerce",
    )
    op.create_index(
        "ix_ai_usage_user_created",
        "ai_usage_events",
        ["user_id", "created_at"],
        schema="commerce",
    )
    op.create_index(
        "ix_ai_usage_provider_model_created",
        "ai_usage_events",
        ["provider_key", "model_key", "created_at"],
        schema="commerce",
    )

    op.create_table(
        "ai_credit_reservations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("operation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("identity.users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("reserved_credits", sa.BigInteger(), nullable=False),
        sa.Column("settled_credits", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("included_credits", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("purchased_credits", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(24), nullable=False, server_default="reserved"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("settled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "reserved_credits >= 0",
            name="ck_ai_credit_reservations_reserved_credits_nonnegative",
        ),
        sa.CheckConstraint(
            "settled_credits >= 0",
            name="ck_ai_credit_reservations_settled_credits_nonnegative",
        ),
        sa.CheckConstraint(
            "included_credits >= 0",
            name="ck_ai_credit_reservations_included_credits_nonnegative",
        ),
        sa.CheckConstraint(
            "purchased_credits >= 0",
            name="ck_ai_credit_reservations_purchased_credits_nonnegative",
        ),
        sa.UniqueConstraint("operation_id", name="uq_ai_credit_reservation_operation"),
        schema="commerce",
    )
    op.create_index(
        "ix_ai_credit_reservations_user_id",
        "ai_credit_reservations",
        ["user_id"],
        schema="commerce",
    )

    ledger_columns = {
        column["name"]
        for column in inspector.get_columns("wallet_ledger_entries", schema="commerce")
    }
    if "ai_usage_event_id" not in ledger_columns:
        op.add_column(
            "wallet_ledger_entries",
            sa.Column("ai_usage_event_id", postgresql.UUID(as_uuid=True), nullable=True),
            schema="commerce",
        )
    if "idempotency_key" not in ledger_columns:
        op.add_column(
            "wallet_ledger_entries",
            sa.Column("idempotency_key", sa.String(160), nullable=True),
            schema="commerce",
        )

    ledger_foreign_keys = {
        foreign_key["name"]
        for foreign_key in inspector.get_foreign_keys("wallet_ledger_entries", schema="commerce")
    }
    if "fk_wallet_ledger_entries_ai_usage_event_id_ai_usage_events" not in ledger_foreign_keys:
        op.create_foreign_key(
            "fk_wallet_ledger_entries_ai_usage_event_id_ai_usage_events",
            "wallet_ledger_entries",
            "ai_usage_events",
            ["ai_usage_event_id"],
            ["id"],
            source_schema="commerce",
            referent_schema="commerce",
            ondelete="RESTRICT",
        )

    ledger_unique_constraints = {
        constraint["name"]
        for constraint in inspector.get_unique_constraints(
            "wallet_ledger_entries", schema="commerce"
        )
    }
    if "uq_wallet_ledger_entries_idempotency_key" not in ledger_unique_constraints:
        op.create_unique_constraint(
            "uq_wallet_ledger_entries_idempotency_key",
            "wallet_ledger_entries",
            ["idempotency_key"],
            schema="commerce",
        )

    for table in ("ai_usage_events", "ai_credit_reservations"):
        op.execute(f"ALTER TABLE commerce.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY {table}_owner_read ON commerce.{table}
            FOR SELECT USING (user_id = app.current_user_id() OR {_ADMIN_CHECK})
        """)
        if table == "ai_usage_events":
            op.execute("""
                CREATE POLICY ai_usage_events_owner_insert ON commerce.ai_usage_events
                FOR INSERT WITH CHECK (
                    billing_scope = 'user' AND user_id = app.current_user_id()
                )
            """)
        else:
            op.execute(f"""
                CREATE POLICY {table}_owner_insert ON commerce.{table}
                FOR INSERT WITH CHECK (user_id = app.current_user_id() OR {_ADMIN_CHECK})
            """)
        if table == "ai_credit_reservations":
            op.execute(f"""
                CREATE POLICY {table}_owner_update ON commerce.{table}
                FOR UPDATE USING (user_id = app.current_user_id() OR {_ADMIN_CHECK})
                WITH CHECK (user_id = app.current_user_id() OR {_ADMIN_CHECK})
            """)

    op.execute("""
        CREATE POLICY ai_usage_events_platform_ingestion ON commerce.ai_usage_events
        FOR INSERT
        WITH CHECK (
            billing_scope = 'platform'
            AND user_id IS NULL
            AND current_setting('app.service_context', true) = 'curriculum_ingestion'
        )
    """)

    for table in ("ai_model_catalog", "ai_model_price_versions", "plan_entitlements"):
        op.execute(f"ALTER TABLE commerce.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY {table}_public_read ON commerce.{table}
            FOR SELECT USING (true)
        """)
        op.execute(f"""
            CREATE POLICY {table}_admin_write ON commerce.{table}
            FOR ALL USING ({_ADMIN_CHECK}) WITH CHECK ({_ADMIN_CHECK})
        """)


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

            IF OLD.id IS DISTINCT FROM NEW.id
                OR OLD.model_id IS DISTINCT FROM NEW.model_id
                OR OLD.version IS DISTINCT FROM NEW.version
                OR OLD.currency IS DISTINCT FROM NEW.currency
                OR OLD.input_usd_per_million IS DISTINCT FROM NEW.input_usd_per_million
                OR OLD.output_usd_per_million IS DISTINCT FROM NEW.output_usd_per_million
                OR (
                    OLD.cached_input_usd_per_million
                    IS DISTINCT FROM NEW.cached_input_usd_per_million
                )
                OR OLD.reasoning_usd_per_million IS DISTINCT FROM NEW.reasoning_usd_per_million
                OR OLD.cache_write_usd_per_million IS DISTINCT FROM NEW.cache_write_usd_per_million
                OR OLD.input_credits_per_million
                    IS DISTINCT FROM NEW.input_credits_per_million
                OR OLD.output_credits_per_million
                    IS DISTINCT FROM NEW.output_credits_per_million
                OR (
                    OLD.cached_input_credits_per_million
                    IS DISTINCT FROM NEW.cached_input_credits_per_million
                )
                OR (
                    OLD.reasoning_credits_per_million
                    IS DISTINCT FROM NEW.reasoning_credits_per_million
                )
                OR (
                    OLD.cache_write_credits_per_million
                    IS DISTINCT FROM NEW.cache_write_credits_per_million
                )
                OR OLD.effective_from IS DISTINCT FROM NEW.effective_from
                OR OLD.source_reference IS DISTINCT FROM NEW.source_reference
                OR OLD.created_by IS DISTINCT FROM NEW.created_by
                OR OLD.created_at IS DISTINCT FROM NEW.created_at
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
    op.execute("""
        CREATE TRIGGER ai_model_price_versions_immutable
        BEFORE UPDATE OR DELETE ON commerce.ai_model_price_versions
        FOR EACH ROW EXECUTE FUNCTION commerce.protect_ai_model_price_history()
    """)

    op.execute("""
        CREATE OR REPLACE FUNCTION commerce.reject_financial_record_mutation()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, commerce
        AS $function$
        BEGIN
            RAISE EXCEPTION 'Financial ledger records are immutable'
                USING ERRCODE = '42501';
        END;
        $function$
    """)
    op.execute("""
        CREATE TRIGGER wallet_ledger_entries_immutable
        BEFORE UPDATE OR DELETE ON commerce.wallet_ledger_entries
        FOR EACH ROW EXECUTE FUNCTION commerce.reject_financial_record_mutation()
    """)
    op.execute("""
        CREATE TRIGGER ai_usage_events_immutable
        BEFORE UPDATE OR DELETE ON commerce.ai_usage_events
        FOR EACH ROW EXECUTE FUNCTION commerce.reject_financial_record_mutation()
    """)

    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gilani_runtime') THEN
                GRANT SELECT, INSERT ON commerce.ai_usage_events TO gilani_runtime;
                GRANT SELECT, INSERT, UPDATE ON commerce.ai_credit_reservations TO gilani_runtime;
                GRANT SELECT ON commerce.ai_model_catalog,
                    commerce.ai_model_price_versions, commerce.plan_entitlements TO gilani_runtime;
                GRANT INSERT ON commerce.ai_model_catalog,
                    commerce.ai_model_price_versions, commerce.plan_entitlements TO gilani_runtime;
                GRANT UPDATE ON commerce.ai_model_catalog,
                    commerce.ai_model_price_versions, commerce.plan_entitlements TO gilani_runtime;
                GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA commerce TO gilani_runtime;
            END IF;
        END;
        $$;
    """)


def downgrade() -> None:
    op.execute(
        "DROP TRIGGER IF EXISTS ai_model_price_versions_immutable "
        "ON commerce.ai_model_price_versions"
    )
    op.execute("DROP FUNCTION IF EXISTS commerce.protect_ai_model_price_history()")
    op.execute("DROP TRIGGER IF EXISTS ai_usage_events_immutable ON commerce.ai_usage_events")
    op.execute(
        "DROP TRIGGER IF EXISTS wallet_ledger_entries_immutable ON commerce.wallet_ledger_entries",
    )
    op.execute("DROP FUNCTION IF EXISTS commerce.reject_financial_record_mutation()")
    for table in ("ai_usage_events", "ai_credit_reservations"):
        op.execute(f"DROP POLICY IF EXISTS {table}_owner_read ON commerce.{table}")
        op.execute(f"DROP POLICY IF EXISTS {table}_owner_insert ON commerce.{table}")
        op.execute(f"DROP POLICY IF EXISTS {table}_owner_update ON commerce.{table}")
        op.execute(f"ALTER TABLE commerce.{table} DISABLE ROW LEVEL SECURITY")
    op.execute(
        "DROP POLICY IF EXISTS ai_usage_events_platform_ingestion ON commerce.ai_usage_events"
    )
    for table in ("ai_model_catalog", "ai_model_price_versions", "plan_entitlements"):
        op.execute(f"DROP POLICY IF EXISTS {table}_public_read ON commerce.{table}")
        op.execute(f"DROP POLICY IF EXISTS {table}_admin_write ON commerce.{table}")
        op.execute(f"ALTER TABLE commerce.{table} DISABLE ROW LEVEL SECURITY")
    op.drop_constraint(
        "uq_wallet_ledger_entries_idempotency_key",
        "wallet_ledger_entries",
        schema="commerce",
        type_="unique",
    )
    op.drop_constraint(
        "fk_wallet_ledger_entries_ai_usage_event_id_ai_usage_events",
        "wallet_ledger_entries",
        schema="commerce",
        type_="foreignkey",
    )
    op.drop_column("wallet_ledger_entries", "idempotency_key", schema="commerce")
    op.drop_column("wallet_ledger_entries", "ai_usage_event_id", schema="commerce")
    op.drop_index(
        "ix_ai_credit_reservations_user_id",
        table_name="ai_credit_reservations",
        schema="commerce",
    )
    op.drop_index(
        "ix_ai_usage_provider_model_created",
        table_name="ai_usage_events",
        schema="commerce",
    )
    op.drop_index("ix_ai_usage_user_created", table_name="ai_usage_events", schema="commerce")
    op.drop_index(
        "uq_ai_model_price_current",
        table_name="ai_model_price_versions",
        schema="commerce",
    )
    op.drop_index(
        "ix_ai_model_price_effective",
        table_name="ai_model_price_versions",
        schema="commerce",
    )
    for table in (
        "ai_credit_reservations",
        "ai_usage_events",
        "plan_entitlements",
        "ai_model_price_versions",
        "ai_model_catalog",
    ):
        op.drop_table(table, schema="commerce")
    op.drop_column("wallet_accounts", "included_period_end", schema="commerce")
    op.drop_column("wallet_accounts", "included_period_start", schema="commerce")
    op.drop_column("wallet_accounts", "included_credits_remaining", schema="commerce")

# fmt: on
