"""Initial portable 8-schema PostgreSQL + RLS baseline.

Revision ID: 0001_portable_baseline
Revises:
Create Date: 2026-11-29
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0001_portable_baseline"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMAS = (
    "app",
    "identity",
    "learning",
    "knowledge",
    "commerce",
    "communications",
    "analytics",
    "audit",
    "extensions",
)


def upgrade() -> None:
    for schema in SCHEMAS:
        op.execute(f"CREATE SCHEMA IF NOT EXISTS {schema};")

    op.execute("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;")

    op.execute(
        """
        CREATE OR REPLACE FUNCTION app.current_user_id()
        RETURNS uuid
        LANGUAGE sql
        STABLE
        AS $$
            SELECT NULLIF(current_setting('app.user_id', true), '')::uuid
        $$;
        """
    )

    # Create runtime role only if the current migration role has CREATEROLE.
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gilani_runtime') THEN
                IF EXISTS (
                    SELECT 1 FROM pg_roles
                    WHERE rolname = current_user AND (rolcreaterole OR rolsuper)
                ) THEN
                    CREATE ROLE gilani_runtime NOINHERIT;
                END IF;
            END IF;
        END;
        $$;
        """
    )

    # Create baseline tables only. These tables are introduced by later
    # migrations; excluding them prevents metadata from pre-creating tables
    # that those migrations need to create on a clean database.
    from api.db.models import Base

    bind = op.get_bind()
    later_migration_tables = {
        "guardian_consents",
        "revision_schedules",
        "revision_reminder_deliveries",
        "schools",
        "teacher_applications",
        "teacher_profiles",
        "school_memberships",
        "teacher_student_assignments",
        "ai_model_catalog",
        "ai_model_price_versions",
        "plan_entitlements",
        "ai_usage_events",
        "ai_credit_reservations",
        "ai_provider_invoices",
        "ai_provider_invoice_lines",
        "ai_task_routing_policies",
        "payment_price_versions",
        "ai_provider_spend_limits",
    }
    baseline_tables = [
        table for table in Base.metadata.sorted_tables if table.name not in later_migration_tables
    ]
    Base.metadata.create_all(bind=bind, tables=baseline_tables, checkfirst=True)

    # Seed canonical role keys
    op.execute(
        """
        INSERT INTO identity.roles (key, description) VALUES
            ('student', 'Learner account'),
            ('teacher', 'Teacher / escalation reviewer account'),
            ('admin', 'Platform administrator account')
        ON CONFLICT (key) DO NOTHING;
        """
    )

    # Enable portable RLS on sensitive user-owned tables
    user_owned_tables = (
        ("identity", "user_profiles"),
        ("learning", "conversations"),
        ("learning", "messages"),
        ("learning", "message_feedback"),
        ("learning", "quizzes"),
        ("learning", "quiz_attempts"),
        ("learning", "study_plans"),
        ("learning", "study_plan_items"),
        ("learning", "escalations"),
        ("knowledge", "notes"),
        ("knowledge", "note_chunks"),
        ("commerce", "payments"),
        ("commerce", "subscriptions"),
        ("commerce", "wallet_accounts"),
        ("commerce", "wallet_ledger_entries"),
        ("communications", "notifications"),
    )

    for schema, table in user_owned_tables:
        op.execute(f"ALTER TABLE {schema}.{table} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"DROP POLICY IF EXISTS {table}_owner_isolation ON {schema}.{table};")
        op.execute(
            f"""
            CREATE POLICY {table}_owner_isolation ON {schema}.{table}
            USING (user_id = app.current_user_id())
            WITH CHECK (user_id = app.current_user_id());
            """
        )

    # Least-privilege runtime grants (applied when gilani_runtime exists)
    op.execute(
        """
        DO $$
        DECLARE
            s text;
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gilani_runtime') THEN
                FOREACH s IN ARRAY ARRAY[
                    'app', 'identity', 'learning', 'knowledge',
                    'commerce', 'communications', 'analytics', 'audit', 'extensions'
                ] LOOP
                    EXECUTE format('GRANT USAGE ON SCHEMA %I TO gilani_runtime', s);
                END LOOP;
                GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA
                    identity, learning, knowledge, commerce, communications, analytics
                    TO gilani_runtime;
                GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA audit TO gilani_runtime;
            END IF;
        END;
        $$;
        """
    )


def downgrade() -> None:
    # Dropping all domain schemas reverses the baseline cleanly on scratch DBs.
    for schema in reversed(SCHEMAS):
        if schema == "extensions":
            continue
        op.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE;")
