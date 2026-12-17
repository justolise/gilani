"""
Unit tests for AI Pre-stream Grounding and Tool Execution.
"""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, patch

import pytest

from api.ai.tools.grounding import (
    GroundingArtifacts,
    execute_code_sandboxed,
    execute_web_search,
    run_pre_stream_grounding,
)


@pytest.mark.asyncio
async def test_execute_web_search_with_mock_tavily():
    mock_resp = AsyncMock()
    mock_resp.status_code = 200
    mock_resp.json = lambda: {
        "answer": "KCSE 2024 took place in November 2024.",
        "results": [
            {
                "title": "KNEC Official Timetable",
                "url": "https://knec.ac.ke/timetable-2024",
                "content": "Official dates for KCSE 2024 examinations across Kenya.",
            }
        ],
    }

    with (
        patch("api.core.config.settings.tavily_api_key", "mock-tavily-key"),
        patch("httpx.AsyncClient.post", return_value=mock_resp),
    ):
        text, sources = await execute_web_search("What are the KCSE 2024 dates?")
        assert "KCSE 2024 took place" in text
        assert "[W1]" in text
        assert len(sources) == 1
        assert sources[0]["url"] == "https://knec.ac.ke/timetable-2024"


@pytest.mark.asyncio
async def test_execute_code_sandboxed_with_mock_judge0():
    mock_resp = AsyncMock()
    mock_resp.status_code = 200
    mock_resp.json = lambda: {
        "status": {"description": "Accepted"},
        "stdout": "42\n",
        "stderr": "",
    }

    with (
        patch("api.core.config.settings.judge0_api_key", "mock-judge0-key"),
        patch("httpx.AsyncClient.post", return_value=mock_resp),
    ):
        output = await execute_code_sandboxed("print(6 * 7)", "python")
        assert "Execution Status: Accepted" in output
        assert "42" in output


@pytest.mark.asyncio
async def test_run_pre_stream_grounding_triggers_web_search():
    user_id = uuid.uuid4()
    mock_tavily_res = (
        "Search Summary: Verified KCSE 2024 past paper details.",
        [{"title": "KCSE Paper", "url": "https://knec.ac.ke/paper"}],
    )

    mock_search = AsyncMock(return_value=mock_tavily_res)
    with (
        patch("api.core.config.settings.tavily_api_key", "mock-key"),
        patch("api.ai.tools.grounding.execute_web_search", new=mock_search),
    ):
        artifacts: GroundingArtifacts = await run_pre_stream_grounding(
            user_prompt="Can you provide the KCSE 2024 marking scheme for Chemistry?",
            user_id=user_id,
            rag_context="Chapter 4: Acids and Bases",
        )

        formatted = artifacts.formatted_context()
        assert "<curriculum_notes>" in formatted
        assert "Chapter 4: Acids and Bases" in formatted
        assert "<verified_web_search_grounding>" in formatted
        assert "Verified KCSE 2024 past paper details." in formatted
        assert len(artifacts.sources) == 1


@pytest.mark.asyncio
async def test_pooled_http_client_does_not_close_shared_client():
    from unittest.mock import MagicMock

    from api.core.http_client import pooled_http_client

    shared_client = MagicMock()
    with patch("api.core.http_client.get_http_client", return_value=shared_client):
        async with pooled_http_client() as client:
            assert client is shared_client
    shared_client.aclose.assert_not_called()
