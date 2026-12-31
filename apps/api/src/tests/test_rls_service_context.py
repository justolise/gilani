"""Regression tests for transaction-local RLS service contexts."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from api.db.session import _apply_rls_user_context, set_rls_service_context


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "context",
    [
        "payments_callback",
        "weekly_digest",
        "revision_reminders",
        "curriculum_ingestion",
        "contact_form",
        "account_deletion",
    ],
)
async def test_allowlisted_service_context_is_transaction_local(context: str):
    session = AsyncMock()

    await set_rls_service_context(session, context)

    session.execute.assert_awaited_once()
    statement = str(session.execute.await_args.args[0])
    assert "set_config('app.service_context'" in statement
    assert session.execute.await_args.args[1] == {"service_context": context}


@pytest.mark.asyncio
@pytest.mark.parametrize("context", ["admin", "guardian_consent"])
async def test_unrecognized_service_context_is_rejected(context: str):
    session = AsyncMock()

    with pytest.raises(ValueError, match="Unsupported RLS service context"):
        await set_rls_service_context(session, context)

    session.execute.assert_not_awaited()


def test_user_rls_context_is_reapplied_when_a_new_transaction_begins():
    user_id = "11111111-1111-1111-1111-111111111111"
    session = SimpleNamespace(info={"rls_user_id": user_id})
    connection = MagicMock()

    _apply_rls_user_context(session, object(), connection)

    connection.execute.assert_called_once()
    assert "set_config('app.user_id'" in str(connection.execute.call_args.args[0])
    assert connection.execute.call_args.args[1] == {"user_id": user_id}


def test_transaction_without_a_user_does_not_inherit_a_rls_identity():
    session = SimpleNamespace(info={})
    connection = MagicMock()

    _apply_rls_user_context(session, object(), connection)

    connection.execute.assert_not_called()
