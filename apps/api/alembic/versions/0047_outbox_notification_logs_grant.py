"""Grant outbox worker table access on communications.notification_logs and newsletter_subscribers.

Revision ID: 0047_outbox_comms_grants
Revises: 0046_tighten_comms_rls
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0047_outbox_comms_grants"
down_revision: str | Sequence[str] | None = "0046_tighten_comms_rls"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        GRANT SELECT, INSERT ON communications.notification_logs TO gilani_outbox_worker;
        GRANT SELECT ON communications.newsletter_subscribers TO gilani_outbox_worker;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        REVOKE SELECT ON communications.newsletter_subscribers FROM gilani_outbox_worker;
        REVOKE SELECT, INSERT ON communications.notification_logs FROM gilani_outbox_worker;
        """
    )
