"""Tests for the combined Render API/Arq process supervisor."""

from __future__ import annotations

import pytest

from api.run_services import _api_environment, _worker_environment


def test_worker_credentials_are_not_inherited_by_uvicorn(monkeypatch: pytest.MonkeyPatch) -> None:
    worker_url = "postgresql+asyncpg://gilani_outbox_login:secret@db.example.test/postgres"
    worker_role = "gilani_outbox_login"
    monkeypatch.setenv("OUTBOX_WORKER_DATABASE_URL", worker_url)
    monkeypatch.setenv("OUTBOX_WORKER_LOGIN_ROLE", worker_role)

    api_environment = _api_environment()
    worker_environment = _worker_environment()

    assert "OUTBOX_WORKER_DATABASE_URL" not in api_environment
    assert "OUTBOX_WORKER_LOGIN_ROLE" not in api_environment
    assert worker_environment["OUTBOX_WORKER_DATABASE_URL"] == worker_url
    assert worker_environment["OUTBOX_WORKER_LOGIN_ROLE"] == worker_role
