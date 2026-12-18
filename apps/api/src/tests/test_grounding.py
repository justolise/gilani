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
    should_pre_search_web,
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


def test_brave_key_alone_enables_pre_search():
    with (
        patch("api.core.config.settings.tavily_api_key", ""),
        patch("api.core.config.settings.brave_search_api_key", "brave-test-key"),
    ):
        assert should_pre_search_web("What is the latest KCSE timetable?")


@pytest.mark.asyncio
async def test_run_pre_stream_grounding_uses_brave_when_tavily_is_not_configured():
    mock_results = (
        "Verified results from Brave Search.",
        [{"title": "KNEC", "url": "https://knec.ac.ke"}],
    )
    mock_search = AsyncMock(return_value=mock_results)
    with (
        patch("api.core.config.settings.tavily_api_key", ""),
        patch("api.core.config.settings.brave_search_api_key", "brave-test-key"),
        patch("api.ai.tools.grounding.execute_web_search", new=mock_search),
    ):
        artifacts = await run_pre_stream_grounding(
            user_prompt="What is the latest KCSE timetable?",
            user_id=uuid.uuid4(),
        )

    mock_search.assert_awaited_once()
    assert artifacts.web_results == "Verified results from Brave Search."
    assert artifacts.sources[0]["title"] == "KNEC"


@pytest.mark.asyncio
async def test_tavily_failure_falls_back_to_brave_search():
    from unittest.mock import MagicMock

    tavily_response = MagicMock()
    tavily_response.status_code = 503
    tavily_response.text = "temporarily unavailable"

    brave_response = MagicMock()
    brave_response.status_code = 200
    brave_response.json.return_value = {
        "web": {
            "results": [
                {
                    "title": "KNEC official",
                    "url": "https://knec.ac.ke",
                    "description": "Official examination information.",
                }
            ]
        }
    }

    client = MagicMock()
    client.post = AsyncMock(return_value=tavily_response)
    client.get = AsyncMock(return_value=brave_response)

    with (
        patch("api.core.config.settings.tavily_api_key", "tavily-test-key"),
        patch("api.core.config.settings.brave_search_api_key", "brave-test-key"),
        patch("api.ai.tools.grounding.get_http_client", return_value=client),
    ):
        text, sources = await execute_web_search("latest KCSE timetable")

    client.post.assert_awaited_once()
    client.get.assert_awaited_once()
    assert "KNEC official" in text
    assert sources == [{"title": "KNEC official", "url": "https://knec.ac.ke"}]


@pytest.mark.asyncio
async def test_empty_tavily_results_fall_back_to_brave_search():
    from unittest.mock import MagicMock

    tavily_response = MagicMock()
    tavily_response.status_code = 200
    tavily_response.json.return_value = {"answer": "", "results": []}

    brave_response = MagicMock()
    brave_response.status_code = 200
    brave_response.json.return_value = {
        "web": {
            "results": [
                {
                    "title": "Kenya National Bureau of Statistics",
                    "url": "https://knbs.or.ke",
                    "description": "Official statistics.",
                }
            ]
        }
    }

    client = MagicMock()
    client.post = AsyncMock(return_value=tavily_response)
    client.get = AsyncMock(return_value=brave_response)

    with (
        patch("api.core.config.settings.tavily_api_key", "tavily-test-key"),
        patch("api.core.config.settings.brave_search_api_key", "brave-test-key"),
        patch("api.ai.tools.grounding.get_http_client", return_value=client),
    ):
        text, sources = await execute_web_search("latest KNBS statistics")

    assert "Kenya National Bureau" in text
    assert sources[0]["url"] == "https://knbs.or.ke"
