"""Restrict payment and wallet-ledger writes to required columns/operations.

Revision ID: 0042_financial_role_privilege_hardening
Revises: 0041_worker_login_isolation
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0042_financial_role_privilege_hardening"
down_revision: str | Sequence[str] | None = "0041_worker_login_isolation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Fail closed if the expected role foundation has not been installed.
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gilani_runtime')
               OR NOT EXISTS (
                   SELECT 1 FROM pg_roles
                   WHERE rolname = 'gilani_account_deletion_worker'
               ) THEN
                RAISE EXCEPTION
                    'Required GilaniAI runtime/worker roles are missing';
            END IF;
        END $$;
        """
    )

    # The API payment flow only changes the lifecycle fields after initiation.
    # Price, amount, user, idempotency and phone data are not API-mutable.
    op.execute(
        """
        REVOKE UPDATE, DELETE ON commerce.payments FROM gilani_runtime;
        GRANT UPDATE (
            status,
            checkout_request_id,
            provider_receipt,
            updated_at
        ) ON commerce.payments TO gilani_runtime;
        """
    )

    # Account deletion only anonymizes the phone number on retained payments.
    # It must not change the payment amount, status, price snapshot or receipt.
    op.execute(
        """
        REVOKE UPDATE ON commerce.payments FROM gilani_account_deletion_worker;
        GRANT UPDATE (phone_number, updated_at)
            ON commerce.payments TO gilani_account_deletion_worker;
        """
    )

    # Ledger rows are append-only. The existing database trigger remains an
    # independent invariant; these grants prevent ordinary roles reaching it.
    op.execute(
        """
        REVOKE UPDATE, DELETE
            ON commerce.wallet_ledger_entries FROM gilani_runtime;
        REVOKE SELECT, UPDATE
            ON commerce.wallet_ledger_entries FROM gilani_account_deletion_worker;
        """
    )

    # Account deletion retains subscription, wallet and ledger evidence; it
    # does not need to read or mutate these tables.
    op.execute(
        """
        REVOKE SELECT, UPDATE
            ON commerce.subscriptions, commerce.wallet_accounts
            FROM gilani_account_deletion_worker;
        """
    )


def downgrade() -> None:
    # Restore the broader pre-0042 grants. This is a security downgrade and
    # should only be used when the operator explicitly accepts that risk.
    op.execute(
        """
        REVOKE UPDATE (
            status,
            checkout_request_id,
            provider_receipt,
            updated_at
        ) ON commerce.payments FROM gilani_runtime;
        GRANT UPDATE, DELETE ON commerce.payments TO gilani_runtime;

        REVOKE UPDATE (phone_number, updated_at)
            ON commerce.payments FROM gilani_account_deletion_worker;
        GRANT UPDATE ON commerce.payments TO gilani_account_deletion_worker;

        GRANT UPDATE, DELETE ON commerce.wallet_ledger_entries TO gilani_runtime;
        GRANT SELECT, UPDATE
            ON commerce.wallet_ledger_entries TO gilani_account_deletion_worker;
        GRANT SELECT, UPDATE
            ON commerce.subscriptions, commerce.wallet_accounts
            TO gilani_account_deletion_worker;
        """
    )
