"""Add dedicated account deletion lifecycle table and database-enforced RLS boundary.

Revision ID: 0040_deletion_lifecycle_rls
Revises: 0039_outbox_events_insert
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0040_deletion_lifecycle_rls"
down_revision: str | Sequence[str] | None = "0039_outbox_events_insert"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ACCOUNT_DELETION_TABLES = (
    ("identity", "users"),
    ("identity", "user_profiles"),
    ("identity", "user_settings"),
    ("identity", "user_identities"),
    ("identity", "user_roles"),
    ("identity", "guardian_consents"),
    ("identity", "schools"),
    ("identity", "teacher_applications"),
    ("identity", "teacher_profiles"),
    ("identity", "school_memberships"),
    ("identity", "teacher_student_assignments"),
    ("learning", "conversations"),
    ("learning", "messages"),
    ("learning", "message_feedback"),
    ("learning", "quizzes"),
    ("learning", "quiz_attempts"),
    ("learning", "study_plans"),
    ("learning", "study_plan_items"),
    ("learning", "escalations"),
    ("learning", "revision_schedules"),
    ("knowledge", "notes"),
    ("knowledge", "note_chunks"),
    ("knowledge", "global_notes"),
    ("commerce", "payments"),
    ("commerce", "subscriptions"),
    ("commerce", "wallet_accounts"),
    ("commerce", "wallet_ledger_entries"),
    ("commerce", "outbox_events"),
    ("communications", "notifications"),
    ("communications", "notification_logs"),
    ("communications", "revision_reminder_deliveries"),
    ("communications", "contact_messages"),
    ("communications", "newsletter_subscribers"),
    ("analytics", "analytics_events"),
    ("audit", "audit_logs"),
)


def upgrade() -> None:
    # 1. Dedicated non-login, non-bypassrls database roles for trusted workers.
    # Membership is assigned separately by migration 0041 to a dedicated login.
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_roles WHERE rolname = 'gilani_account_deletion_worker'
            ) THEN
                CREATE ROLE gilani_account_deletion_worker
                    NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS
                    NOCREATEROLE NOCREATEDB NOREPLICATION;
            END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gilani_outbox_worker') THEN
                CREATE ROLE gilani_outbox_worker
                    NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS
                    NOCREATEROLE NOCREATEDB NOREPLICATION;
            END IF;
        END $$;
        """
    )

    # 2. Dedicated durable account_deletion_requests table in identity schema.
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("account_deletion_requests", schema="identity"):
        op.create_table(
            "account_deletion_requests",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column(
                "user_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("identity.users.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column(
                "outbox_event_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("commerce.outbox_events.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("status", sa.String(length=24), nullable=False, server_default="queued"),
            sa.Column("processing_stage", sa.String(length=48), nullable=True),
            sa.Column("idempotency_key", sa.String(length=160), nullable=False, unique=True),
            sa.Column("status_token_hash", sa.String(length=128), nullable=True),
            sa.Column("requested_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("reason", sa.Text(), nullable=True),
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_error_category", sa.String(length=80), nullable=True),
            sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("now()"),
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("now()"),
            ),
            sa.CheckConstraint(
                "status IN ('requested', 'confirmed', 'queued', 'processing', "
                "'retry_wait', 'completed', 'failed', 'cancelled')",
                name="valid_account_deletion_request_status",
            ),
            schema="identity",
        )
    existing_indexes = {
        idx["name"]
        for idx in sa.inspect(op.get_bind()).get_indexes(
            "account_deletion_requests", schema="identity"
        )
    }
    if "ix_account_deletion_requests_user_id" not in existing_indexes:
        op.create_index(
            "ix_account_deletion_requests_user_id",
            "account_deletion_requests",
            ["user_id"],
            schema="identity",
        )
    if "ix_account_deletion_requests_outbox_event_id" not in existing_indexes:
        op.create_index(
            "ix_account_deletion_requests_outbox_event_id",
            "account_deletion_requests",
            ["outbox_event_id"],
            schema="identity",
        )
    if "ix_account_deletion_requests_status_token_hash" not in existing_indexes:
        op.create_index(
            "ix_account_deletion_requests_status_token_hash",
            "account_deletion_requests",
            ["status_token_hash"],
            schema="identity",
        )
    if "uq_account_deletion_requests_active_user" not in existing_indexes:
        op.create_index(
            "uq_account_deletion_requests_active_user",
            "account_deletion_requests",
            ["user_id"],
            unique=True,
            schema="identity",
            postgresql_where=sa.text(
                "status IN ('requested', 'confirmed', 'queued', 'processing', 'retry_wait')"
            ),
        )

    # 3. Idempotent backfill from historical outbox account.deletion.execute rows.
    op.execute(
        """
        INSERT INTO identity.account_deletion_requests (
            id,
            user_id,
            outbox_event_id,
            status,
            processing_stage,
            idempotency_key,
            status_token_hash,
            attempts,
            next_attempt_at,
            last_error_category,
            confirmed_at,
            completed_at,
            created_at,
            updated_at
        )
        SELECT
            e.id,
            parsed.user_id,
            e.id,
            CASE
                WHEN e.status = 'processed' THEN 'completed'
                WHEN e.status = 'failed' THEN 'failed'
                WHEN e.processing_stage = 'retry_wait' THEN 'retry_wait'
                WHEN e.processing_stage = 'queued' OR e.processing_stage IS NULL THEN 'queued'
                ELSE 'processing'
            END,
            e.processing_stage,
            'outbox:' || e.id::text,
            NULLIF(e.payload->>'status_token_hash', ''),
            COALESCE(e.attempts, 0),
            e.next_attempt_at,
            e.last_error_category,
            e.created_at,
            e.processed_at,
            e.created_at,
            e.updated_at
        FROM commerce.outbox_events AS e
        CROSS JOIN LATERAL (
            SELECT CASE
                WHEN (e.payload->>'user_id') ~
                    '^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$'
                THEN (e.payload->>'user_id')::uuid
                ELSE NULL
            END AS user_id
        ) AS parsed
        JOIN identity.users AS u ON u.id = parsed.user_id
        WHERE e.event_type = 'account.deletion.execute'
          AND parsed.user_id IS NOT NULL
        ON CONFLICT (idempotency_key) DO NOTHING
        """
    )

    # 4. Replace forgeable GUC policies with role-based PostgreSQL policies.
    for schema, table in _ACCOUNT_DELETION_TABLES:
        # Preserve the table's existing RLS enablement state. Some tables (notably
        # identity.users) intentionally rely on the invoker-visible user lookup;
        # enabling RLS here without restoring their complete owner policies would
        # make app.current_user_id() return NULL for every runtime request.
        policy = f"{table}_account_deletion_access"
        op.execute(f'DROP POLICY IF EXISTS "{policy}" ON {schema}.{table}')
        op.execute(
            f"""
            CREATE POLICY "{policy}" ON {schema}.{table}
            FOR ALL
            USING (pg_has_role(current_user, 'gilani_account_deletion_worker', 'MEMBER'))
            WITH CHECK (pg_has_role(current_user, 'gilani_account_deletion_worker', 'MEMBER'))
            """
        )

    op.execute('DROP POLICY IF EXISTS "outbox_events_worker_access" ON commerce.outbox_events')
    op.execute('DROP POLICY IF EXISTS "outbox_events_admin_access" ON commerce.outbox_events')
    op.execute('DROP POLICY IF EXISTS "outbox_events_status_read" ON commerce.outbox_events')
    op.execute('DROP POLICY IF EXISTS "outbox_events_enqueue_insert" ON commerce.outbox_events')

    op.execute(
        """
        CREATE POLICY "outbox_events_worker_access" ON commerce.outbox_events
        FOR ALL
        USING (pg_has_role(current_user, 'gilani_outbox_worker', 'MEMBER'))
        WITH CHECK (pg_has_role(current_user, 'gilani_outbox_worker', 'MEMBER'))
        """
    )
    op.execute(
        """
        CREATE POLICY "outbox_events_admin_access" ON commerce.outbox_events
        FOR ALL
        USING (
            identity.is_active_administrator(NULLIF(current_setting('app.user_id', true), '')::uuid)
            OR pg_has_role(current_user, 'gilani_outbox_worker', 'MEMBER')
        )
        WITH CHECK (
            identity.is_active_administrator(NULLIF(current_setting('app.user_id', true), '')::uuid)
            OR pg_has_role(current_user, 'gilani_outbox_worker', 'MEMBER')
        )
        """
    )
    op.execute(
        """
        CREATE POLICY "outbox_events_enqueue_insert" ON commerce.outbox_events
        FOR INSERT
        WITH CHECK (
            event_type <> 'account.deletion.execute'
            OR (payload->>'user_id') = NULLIF(current_setting('app.user_id', true), '')
            OR pg_has_role(current_user, 'gilani_account_deletion_worker', 'MEMBER')
            OR pg_has_role(current_user, 'gilani_outbox_worker', 'MEMBER')
        )
        """
    )

    # 5. RLS and grants on identity.account_deletion_requests
    op.execute("ALTER TABLE identity.account_deletion_requests ENABLE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY "account_deletion_requests_owner_select"
        ON identity.account_deletion_requests
        FOR SELECT
        USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
        """
    )
    op.execute(
        """
        CREATE POLICY "account_deletion_requests_owner_insert"
        ON identity.account_deletion_requests
        FOR INSERT
        WITH CHECK (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
        """
    )
    op.execute(
        """
        CREATE POLICY "account_deletion_requests_admin_select"
        ON identity.account_deletion_requests
        FOR SELECT
        USING (
            identity.is_active_administrator(
                NULLIF(current_setting('app.user_id', true), '')::uuid
            )
        )
        """
    )
    op.execute(
        """
        CREATE POLICY "account_deletion_requests_worker_access"
        ON identity.account_deletion_requests
        FOR ALL
        USING (
            pg_has_role(current_user, 'gilani_account_deletion_worker', 'MEMBER')
            OR pg_has_role(current_user, 'gilani_outbox_worker', 'MEMBER')
        )
        WITH CHECK (
            pg_has_role(current_user, 'gilani_account_deletion_worker', 'MEMBER')
            OR pg_has_role(current_user, 'gilani_outbox_worker', 'MEMBER')
        )
        """
    )

    # 6. SECURITY DEFINER lookup for unauthenticated status-token polling
    op.execute(
        """
        CREATE OR REPLACE FUNCTION identity.get_account_deletion_status_by_token_hash(
            p_token_hash text
        )
        RETURNS TABLE (
            status varchar,
            stage varchar,
            attempts integer,
            requested_at timestamptz,
            next_attempt_at timestamptz,
            completed_at timestamptz,
            last_error_category varchar
        )
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = identity, commerce, pg_temp
        AS $$
            SELECT
                r.status,
                r.processing_stage AS stage,
                r.attempts,
                r.created_at AS requested_at,
                r.next_attempt_at,
                r.completed_at,
                r.last_error_category
            FROM identity.account_deletion_requests AS r
            WHERE r.status_token_hash = p_token_hash
            ORDER BY r.created_at DESC
            LIMIT 1;
        $$
        """
    )
    op.execute(
        """
        REVOKE ALL ON FUNCTION
            identity.get_account_deletion_status_by_token_hash(text)
            FROM PUBLIC
        """
    )

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gilani_runtime') THEN
                GRANT SELECT, INSERT ON identity.account_deletion_requests TO gilani_runtime;
                GRANT EXECUTE ON FUNCTION identity.get_account_deletion_status_by_token_hash(text)
                    TO gilani_runtime;
            END IF;
        END $$;
        """
    )

    # 7. Narrow schema and table privileges for dedicated worker roles.
    op.execute(
        """
        GRANT USAGE ON SCHEMA commerce, identity, communications, app TO gilani_outbox_worker;
        GRANT EXECUTE ON FUNCTION identity.is_active_administrator(uuid)
            TO gilani_outbox_worker, gilani_account_deletion_worker;
        GRANT EXECUTE ON FUNCTION
            identity.teacher_can_review_student(uuid, uuid),
            identity.has_teacher_assignment_relationship(uuid, uuid),
            identity.has_active_school_membership(uuid, uuid, text),
            identity.student_owns_conversation(uuid, uuid),
            identity.is_verified_teacher(uuid),
            app.current_user_id()
            TO gilani_account_deletion_worker;
        GRANT EXECUTE ON FUNCTION app.current_user_id() TO gilani_outbox_worker;
        GRANT SELECT, INSERT, UPDATE ON commerce.outbox_events TO gilani_outbox_worker;
        GRANT SELECT ON identity.users TO gilani_outbox_worker;
        GRANT SELECT, INSERT ON communications.notifications TO gilani_outbox_worker;
        GRANT SELECT, UPDATE ON identity.account_deletion_requests TO gilani_outbox_worker;

        GRANT USAGE ON SCHEMA
            identity, learning, knowledge, commerce, communications, analytics, audit, app
            TO gilani_account_deletion_worker;
        GRANT SELECT, UPDATE, DELETE ON identity.users, identity.user_profiles,
            identity.user_settings, identity.user_identities, identity.user_roles,
            identity.guardian_consents, identity.teacher_applications, identity.teacher_profiles,
            identity.school_memberships, identity.teacher_student_assignments
            TO gilani_account_deletion_worker;
        GRANT SELECT, UPDATE ON identity.account_deletion_requests
            TO gilani_account_deletion_worker;
        GRANT SELECT, DELETE ON learning.conversations, learning.messages,
            learning.message_feedback, learning.quizzes, learning.quiz_attempts,
            learning.study_plans, learning.study_plan_items, learning.escalations,
            learning.revision_schedules, knowledge.notes, knowledge.note_chunks,
            communications.notifications, communications.notification_logs,
            communications.revision_reminder_deliveries,
            communications.contact_messages, communications.newsletter_subscribers,
            analytics.analytics_events
            TO gilani_account_deletion_worker;
        GRANT SELECT, UPDATE ON identity.schools, knowledge.global_notes,
            learning.escalations
            TO gilani_account_deletion_worker;
        GRANT SELECT, INSERT ON audit.audit_logs TO gilani_account_deletion_worker;
        GRANT SELECT, UPDATE ON commerce.payments, commerce.subscriptions,
            commerce.wallet_accounts, commerce.wallet_ledger_entries, commerce.outbox_events
            TO gilani_account_deletion_worker;
        """
    )


def downgrade() -> None:
    # Do not silently discard durable deletion lifecycle history.
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM identity.account_deletion_requests) THEN
                RAISE EXCEPTION
                    'Cannot downgrade while deletion request history exists; archive it first';
            END IF;
        END $$;
        """
    )

    # Restore the pre-0040 policy definitions. This intentionally restores the
    # legacy GUC-based policies only when an operator explicitly downgrades.
    op.execute("DROP FUNCTION IF EXISTS identity.get_account_deletion_status_by_token_hash(text)")
    op.execute("DROP TABLE IF EXISTS identity.account_deletion_requests")

    for schema, table in _ACCOUNT_DELETION_TABLES:
        policy = f"{table}_account_deletion_access"
        op.execute(f'DROP POLICY IF EXISTS "{policy}" ON {schema}.{table}')
        op.execute(
            f"""
            CREATE POLICY "{policy}" ON {schema}.{table}
            FOR ALL
            USING (current_setting('app.service_context', true) = 'account_deletion')
            WITH CHECK (current_setting('app.service_context', true) = 'account_deletion')
            """
        )

    for policy in (
        "outbox_events_enqueue_insert",
        "outbox_events_admin_access",
        "outbox_events_worker_access",
        "outbox_events_status_read",
    ):
        op.execute(f'DROP POLICY IF EXISTS "{policy}" ON commerce.outbox_events')

    op.execute(
        """
        CREATE POLICY "outbox_events_worker_access" ON commerce.outbox_events
        FOR ALL
        USING (current_setting('app.service_context', true) = 'outbox_worker')
        WITH CHECK (current_setting('app.service_context', true) = 'outbox_worker')
        """
    )
    op.execute(
        """
        CREATE POLICY "outbox_events_admin_access" ON commerce.outbox_events
        FOR ALL
        USING (current_setting('app.service_context', true) = 'account_deletion_admin')
        WITH CHECK (current_setting('app.service_context', true) = 'account_deletion_admin')
        """
    )
    op.execute(
        """
        CREATE POLICY "outbox_events_status_read" ON commerce.outbox_events
        FOR SELECT
        USING (current_setting('app.service_context', true) = 'account_deletion_status')
        """
    )
    op.execute(
        """
        CREATE POLICY "outbox_events_enqueue_insert" ON commerce.outbox_events
        FOR INSERT
        WITH CHECK (
            event_type <> 'account.deletion.execute'
            OR current_setting('app.service_context', true)
                IN ('account_deletion', 'account_deletion_admin')
        )
        """
    )

    # Worker roles are migration-owned NOLOGIN roles. Remove their grants and
    # memberships after policies no longer reference them.
    op.execute("DROP OWNED BY gilani_account_deletion_worker")
    op.execute("DROP OWNED BY gilani_outbox_worker")
    op.execute("DROP ROLE IF EXISTS gilani_account_deletion_worker")
    op.execute("DROP ROLE IF EXISTS gilani_outbox_worker")
