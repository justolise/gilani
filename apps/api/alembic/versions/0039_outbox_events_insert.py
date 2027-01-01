"""Allow runtime callers to enqueue non-deletion outbox events under RLS.

Revision ID: 0039_outbox_events_insert
Revises: 0038_merge_all_heads
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0039_outbox_events_insert"
down_revision: str | Sequence[str] | None = "0038_merge_all_heads"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute('DROP POLICY IF EXISTS "outbox_events_enqueue_insert" ON commerce.outbox_events')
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


def downgrade() -> None:
    op.execute('DROP POLICY IF EXISTS "outbox_events_enqueue_insert" ON commerce.outbox_events')
