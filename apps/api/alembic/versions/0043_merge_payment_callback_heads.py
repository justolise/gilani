"""Merge payment callback evidence with worker and financial hardening heads.

Revision ID: 0043_merge_payment_callback_heads
Revises: 0042_financial_roles, 0041_payment_callback_evidence
"""

from collections.abc import Sequence

revision: str = "0043_merge_payment_callback_heads"
down_revision: str | Sequence[str] | None = (
    "0042_financial_roles",
    "0041_payment_callback_evidence",
)
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Both parent revisions are intentionally retained. This is a graph-only
    # merge so the callback-evidence and financial-role migrations both apply.
    pass


def downgrade() -> None:
    # A merge revision has no independent schema changes to reverse.
    pass
