"""Notes API search and pagination contract tests."""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db
from api.main import app
from api.schemas.knowledge import NoteListResponse


@pytest.mark.asyncio
async def test_notes_search_and_pagination_are_forwarded_to_service():
    principal = AuthenticatedPrincipal(
        user_id=uuid.uuid4(),
        email="learner@example.test",
        roles=("student",),
        status="active",
    )
    db = AsyncMock()
    response_payload = NoteListResponse(items=[], total=0, limit=25, offset=50)
    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_current_principal] = lambda: principal
    app.dependency_overrides[get_db] = lambda: db

    with patch(
        "api.api.v1.notes.KnowledgeService.list_notes",
        new_callable=AsyncMock,
        return_value=response_payload,
    ) as list_notes:
        try:
            async with AsyncClient(
                transport=ASGITransport(app=app),
                base_url="http://test",
            ) as client:
                response = await client.get(
                    "/v1/notes",
                    params={
                        "search": "quadratic equations",
                        "status": "ready",
                        "limit": 25,
                        "offset": 50,
                    },
                )

            assert response.status_code == 200
            assert response.json()["total"] == 0
            call = list_notes.await_args
            assert call is not None
            params = call.kwargs["params"]
            assert params.search == "quadratic equations"
            assert params.status == "ready"
            assert params.limit == 25
            assert params.offset == 50
        finally:
            app.dependency_overrides.clear()
            app.dependency_overrides.update(previous_overrides)
