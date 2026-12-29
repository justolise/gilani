from __future__ import annotations

import io
import json
import uuid
import zipfile
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from api.auth.provisioning import AuthenticatedPrincipal
from api.schemas.settings import AccountExportResponse
from api.services.account_export_archive import build_account_export_archive


@pytest.mark.asyncio
async def test_archive_includes_export_json_and_original_note_and_chat_files():
    user_id, note_id, message_id, attachment_id = (uuid.uuid4() for _ in range(4))
    principal = AuthenticatedPrincipal(
        user_id=user_id,
        email="learner@example.com",
        roles=("student",),
        status="active",
    )
    export = AccountExportResponse(
        exported_at=datetime(2026, 12, 29, tzinfo=UTC),
        user_id=user_id,
        email="learner@example.com",
        roles=["student"],
        profile={},
        threads_count=0,
        notes_count=1,
        quizzes_count=0,
        plans_count=0,
        records={"notes": [{"id": str(note_id)}]},
    )
    note_result = MagicMock()
    note_result.all.return_value = [(note_id, "Biology notes", "private/notes/original.pdf")]
    shared_result = MagicMock()
    shared_result.all.return_value = []
    message_result = MagicMock()
    message_result.all.return_value = [
        (
            message_id,
            [
                {
                    "file_id": str(attachment_id),
                    "filename": "worksheet.pdf",
                    "mime_type": "application/pdf",
                }
            ],
        )
    ]
    session = AsyncMock()
    session.execute = AsyncMock(side_effect=[note_result, shared_result, message_result])
    storage = MagicMock()
    storage.get_object = AsyncMock(
        side_effect=[b"original note bytes", b"original attachment bytes"]
    )
    with patch(
        "api.services.account_export_archive.get_storage_adapter",
        return_value=storage,
    ):
        result = await build_account_export_archive(session, principal, export)
    with zipfile.ZipFile(io.BytesIO(result)) as archive:
        assert "account-data.json" in archive.namelist()
        note_path = f"files/notes/{note_id}-Biology_notes"
        chat_path = f"files/chat/{message_id}-worksheet.pdf"
        assert archive.read(note_path) == b"original note bytes"
        assert archive.read(chat_path) == b"original attachment bytes"
        manifest = json.loads(archive.read("files/manifest.json"))
        assert manifest["files_included"] == 2
