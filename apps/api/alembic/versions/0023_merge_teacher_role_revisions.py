"""Merge the independent teacher roster and learner progress revisions.

Revision ID: 0023_merge_teacher_role_revisions
Revises: 0022_roster_policy_scope, 0022_teacher_learning_progress
"""

from collections.abc import Sequence

revision: str = "0023_merge_teacher_role_revisions"
down_revision: str | Sequence[str] | None = (
    "0022_roster_policy_scope",
    "0022_teacher_learning_progress",
)
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
