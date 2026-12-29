"""Tests for account-scoped object-storage prefix validation."""

import uuid

import pytest

from api.storage.base import validate_account_storage_prefix


@pytest.mark.parametrize("namespace", ["notes", "chat-attachments"])
def test_accepts_only_supported_user_namespaces(namespace: str) -> None:
    user_id = uuid.uuid4()
    assert validate_account_storage_prefix(f"{namespace}/{user_id}/") == (
        f"{namespace}/{user_id}/"
    )


@pytest.mark.parametrize(
    "prefix",
    [
        "",
        "notes/",
        "notes/not-a-uuid/",
        "notes/../../",
        "other/00000000-0000-4000-8000-000000000000/",
        "notes/00000000-0000-4000-8000-000000000000",
        "notes/00000000-0000-4000-8000-000000000000/child/",
        "/notes/00000000-0000-4000-8000-000000000000/",
    ],
)
def test_rejects_unsafe_or_non_account_prefixes(prefix: str) -> None:
    with pytest.raises(ValueError):
        validate_account_storage_prefix(prefix)
