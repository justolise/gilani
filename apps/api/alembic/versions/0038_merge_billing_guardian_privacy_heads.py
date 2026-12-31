"""Merge the AI billing, guardian consent, and account privacy migration heads.

Revision ID: 0038_merge_billing_guardian_privacy_heads
Revises: 0035_ai_provider_spend_limits, 0035_guardian_consent_secure, 0037_account_deletion_job_status
"""

from typing import Sequence

revision: str = "0038_merge_billing_guardian_privacy_heads"
down_revision: str | Sequence[str] | None = (
    "0035_ai_provider_spend_limits",
    "0035_guardian_consent_secure",
    "0037_account_deletion_job_status",
)
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
