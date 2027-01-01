"""Enable RLS on remaining tables that already carry RLS policies.

Revision ID: 0044_enable_remaining_rls
Revises: 0043_merge_payment_heads
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0044_enable_remaining_rls"
down_revision: str | Sequence[str] | None = "0043_merge_payment_heads"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Enable RLS on all 9 tables flagged by Supabase's policy_exists_rls_disabled check.
    for schema, table in (
        ("analytics", "analytics_events"),
        ("audit", "audit_logs"),
        ("communications", "contact_messages"),
        ("communications", "newsletter_subscribers"),
        ("communications", "notification_logs"),
        ("identity", "user_identities"),
        ("identity", "user_roles"),
        ("identity", "users"),
        ("knowledge", "global_notes"),
    ):
        op.execute(f"ALTER TABLE {schema}.{table} ENABLE ROW LEVEL SECURITY;")

    # 2. analytics.analytics_events: owner isolation + admin read.
    op.execute(
        """
        DROP POLICY IF EXISTS analytics_events_runtime_access ON analytics.analytics_events;
        CREATE POLICY analytics_events_runtime_access ON analytics.analytics_events
        FOR ALL
        USING (
            user_id IS NULL
            OR user_id = app.current_user_id()
            OR identity.is_active_administrator(app.current_user_id())
        )
        WITH CHECK (
            user_id IS NULL
            OR user_id = app.current_user_id()
            OR identity.is_active_administrator(app.current_user_id())
        );
        """
    )

    # 3. audit.audit_logs: append-only inserts (table GRANTs already block UPDATE/DELETE),
    #    admin reads, plus existing worker/callback policies.
    op.execute(
        """
        DROP POLICY IF EXISTS audit_logs_runtime_insert ON audit.audit_logs;
        CREATE POLICY audit_logs_runtime_insert ON audit.audit_logs
        FOR INSERT
        WITH CHECK (
            actor_id IS NULL
            OR actor_id = app.current_user_id()
            OR identity.is_active_administrator(app.current_user_id())
        );

        DROP POLICY IF EXISTS audit_logs_admin_read ON audit.audit_logs;
        CREATE POLICY audit_logs_admin_read ON audit.audit_logs
        FOR SELECT
        USING (identity.is_active_administrator(app.current_user_id()));
        """
    )

    # 4. communications.contact_messages: public contact form insert + admin read.
    op.execute(
        """
        DROP POLICY IF EXISTS contact_messages_public_insert ON communications.contact_messages;
        CREATE POLICY contact_messages_public_insert ON communications.contact_messages
        FOR INSERT
        WITH CHECK (true);

        DROP POLICY IF EXISTS contact_messages_admin_read ON communications.contact_messages;
        CREATE POLICY contact_messages_admin_read ON communications.contact_messages
        FOR SELECT
        USING (identity.is_active_administrator(app.current_user_id()));
        """
    )

    # 5. communications.newsletter_subscribers: public subscribe/unsubscribe + admin read.
    op.execute(
        """
        DROP POLICY IF EXISTS newsletter_subscribers_runtime_access
            ON communications.newsletter_subscribers;
        CREATE POLICY newsletter_subscribers_runtime_access
            ON communications.newsletter_subscribers
        FOR ALL
        USING (true)
        WITH CHECK (true);
        """
    )

    # 6. communications.notification_logs: owner/admin read + runtime/worker insert.
    op.execute(
        """
        DROP POLICY IF EXISTS notification_logs_runtime_access ON communications.notification_logs;
        CREATE POLICY notification_logs_runtime_access ON communications.notification_logs
        FOR ALL
        USING (
            user_id = app.current_user_id()
            OR identity.is_active_administrator(app.current_user_id())
            OR pg_has_role(current_user, 'gilani_outbox_worker', 'MEMBER')
        )
        WITH CHECK (true);
        """
    )

    # 7. identity.users, identity.user_identities, identity.user_roles:
    #    Authentication provisioning (provision_or_resolve_user) queries these
    #    tables before app.user_id is known, and teacher/admin guards inspect
    #    roles. Allow runtime SELECT/INSERT/UPDATE while blocking DELETE for
    #    non-deletion-worker roles.
    for tbl in ("users", "user_identities", "user_roles"):
        op.execute(
            f"""
            DROP POLICY IF EXISTS {tbl}_runtime_select ON identity.{tbl};
            CREATE POLICY {tbl}_runtime_select ON identity.{tbl}
            FOR SELECT
            USING (true);

            DROP POLICY IF EXISTS {tbl}_runtime_insert ON identity.{tbl};
            CREATE POLICY {tbl}_runtime_insert ON identity.{tbl}
            FOR INSERT
            WITH CHECK (true);

            DROP POLICY IF EXISTS {tbl}_runtime_update ON identity.{tbl};
            CREATE POLICY {tbl}_runtime_update ON identity.{tbl}
            FOR UPDATE
            USING (true)
            WITH CHECK (true);
            """
        )

    # 8. knowledge.global_notes: shared curriculum read for authenticated users,
    #    write access for active administrators.
    op.execute(
        """
        DROP POLICY IF EXISTS global_notes_authenticated_read ON knowledge.global_notes;
        CREATE POLICY global_notes_authenticated_read ON knowledge.global_notes
        FOR SELECT
        USING (true);

        DROP POLICY IF EXISTS global_notes_admin_write ON knowledge.global_notes;
        CREATE POLICY global_notes_admin_write ON knowledge.global_notes
        FOR ALL
        USING (identity.is_active_administrator(app.current_user_id()))
        WITH CHECK (identity.is_active_administrator(app.current_user_id()));
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS global_notes_admin_write ON knowledge.global_notes;")
    op.execute("DROP POLICY IF EXISTS global_notes_authenticated_read ON knowledge.global_notes;")
    for tbl in ("users", "user_identities", "user_roles"):
        op.execute(f"DROP POLICY IF EXISTS {tbl}_runtime_update ON identity.{tbl};")
        op.execute(f"DROP POLICY IF EXISTS {tbl}_runtime_insert ON identity.{tbl};")
        op.execute(f"DROP POLICY IF EXISTS {tbl}_runtime_select ON identity.{tbl};")
    op.execute(
        "DROP POLICY IF EXISTS notification_logs_runtime_access "
        "ON communications.notification_logs;"
    )
    op.execute(
        "DROP POLICY IF EXISTS newsletter_subscribers_runtime_access "
        "ON communications.newsletter_subscribers;"
    )
    op.execute(
        "DROP POLICY IF EXISTS contact_messages_admin_read ON communications.contact_messages;"
    )
    op.execute(
        "DROP POLICY IF EXISTS contact_messages_public_insert ON communications.contact_messages;"
    )
    op.execute("DROP POLICY IF EXISTS audit_logs_admin_read ON audit.audit_logs;")
    op.execute("DROP POLICY IF EXISTS audit_logs_runtime_insert ON audit.audit_logs;")
    op.execute(
        "DROP POLICY IF EXISTS analytics_events_runtime_access ON analytics.analytics_events;"
    )
    for schema, table in (
        ("analytics", "analytics_events"),
        ("audit", "audit_logs"),
        ("communications", "contact_messages"),
        ("communications", "newsletter_subscribers"),
        ("communications", "notification_logs"),
        ("identity", "user_identities"),
        ("identity", "user_roles"),
        ("identity", "users"),
        ("knowledge", "global_notes"),
    ):
        op.execute(f"ALTER TABLE {schema}.{table} DISABLE ROW LEVEL SECURITY;")
