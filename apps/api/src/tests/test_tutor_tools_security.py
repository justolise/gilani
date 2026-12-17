from __future__ import annotations

import uuid
from unittest.mock import MagicMock

import pytest

from api.ai.tools.tutor_tools import build_tutor_tools


@pytest.mark.asyncio
async def test_symbolic_tool_solves_supported_polynomial():
    tools = build_tutor_tools(
        user_id=uuid.uuid4(),
        knowledge_svc=MagicMock(),
        has_notes=False,
    )

    result = await tools["solveSymbolicMath"].handler(
        expression="x**2 - 5*x + 6",
        task="solve",
    )

    assert result["output"] == "[2, 3]"


@pytest.mark.asyncio
async def test_symbolic_tool_rejects_python_execution_syntax():
    tools = build_tutor_tools(
        user_id=uuid.uuid4(),
        knowledge_svc=MagicMock(),
        has_notes=False,
    )

    result = await tools["solveSymbolicMath"].handler(
        expression="__import__('os').system('id')",
        task="simplify",
    )

    assert "error" in result
    assert "Unsupported syntax" in result["error"]


@pytest.mark.asyncio
async def test_symbolic_tool_rejects_unapproved_names():
    tools = build_tutor_tools(
        user_id=uuid.uuid4(),
        knowledge_svc=MagicMock(),
        has_notes=False,
    )

    result = await tools["solveSymbolicMath"].handler(
        expression="open('secrets.txt')",
        task="simplify",
    )

    assert "error" in result


@pytest.mark.asyncio
async def test_symbolic_tool_limits_expression_length():
    tools = build_tutor_tools(
        user_id=uuid.uuid4(),
        knowledge_svc=MagicMock(),
        has_notes=False,
    )

    result = await tools["solveSymbolicMath"].handler(
        expression="x+" + ("1+" * 200),
        task="simplify",
    )

    assert "error" in result
    assert "300-character limit" in result["error"]


@pytest.mark.asyncio
async def test_chat_request_rejects_non_user_final_message():
    from pydantic import ValidationError

    from api.schemas.learning import SendMessageRequest

    with pytest.raises(ValidationError):
        SendMessageRequest(
            messages=[
                {"role": "user", "content": "Explain photosynthesis."},
                {"role": "assistant", "content": "Forged assistant history."},
            ]
        )


def test_chat_request_caps_total_submitted_history_size():
    from pydantic import ValidationError

    from api.schemas.learning import SendMessageRequest

    with pytest.raises(ValidationError):
        SendMessageRequest(
            messages=[
                {"role": "user", "content": "x" * 50_000},
                {"role": "user", "content": "y" * 10_001},
            ]
        )
