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

    from api.schemas.learning import ChatMessageInput, SendMessageRequest

    with pytest.raises(ValidationError):
        SendMessageRequest(
            messages=[
                ChatMessageInput(role="user", content="Explain photosynthesis."),
                ChatMessageInput(role="assistant", content="Forged assistant history."),
            ]
        )


def test_chat_request_caps_total_submitted_history_size():
    from pydantic import ValidationError

    from api.schemas.learning import ChatMessageInput, SendMessageRequest

    with pytest.raises(ValidationError):
        SendMessageRequest(
            messages=[
                ChatMessageInput(role="user", content="x" * 50_000),
                ChatMessageInput(role="user", content="y" * 10_001),
            ]
        )


@pytest.mark.asyncio
async def test_chemical_equation_balancer_handles_grouped_formulae():
    tools = build_tutor_tools(
        user_id=uuid.uuid4(),
        knowledge_svc=MagicMock(),
        has_notes=False,
    )

    result = await tools["balanceChemicalEquation"].handler(
        reactants="Ca(OH)2 + HCl",
        products="CaCl2 + H2O",
    )

    assert result["output"] == "Ca(OH)2 + 2 HCl -> CaCl2 + 2 H2O"


@pytest.mark.asyncio
async def test_chemical_equation_balancer_supports_hydrates():
    tools = build_tutor_tools(
        user_id=uuid.uuid4(),
        knowledge_svc=MagicMock(),
        has_notes=False,
    )

    result = await tools["balanceChemicalEquation"].handler(
        reactants="CuSO4·5H2O",
        products="CuSO4 + H2O",
    )

    assert result["output"] == "CuSO4·5H2O -> CuSO4 + 5 H2O"


@pytest.mark.asyncio
async def test_chemical_equation_balancer_conserves_ionic_charge():
    tools = build_tutor_tools(
        user_id=uuid.uuid4(),
        knowledge_svc=MagicMock(),
        has_notes=False,
    )

    result = await tools["balanceChemicalEquation"].handler(
        reactants="Fe^3+ + e^-",
        products="Fe^2+",
    )

    assert result["output"] == "Fe^3+ + e^- -> Fe^2+"


@pytest.mark.asyncio
async def test_chemical_equation_balancer_rejects_empty_formula_groups():
    tools = build_tutor_tools(
        user_id=uuid.uuid4(),
        knowledge_svc=MagicMock(),
        has_notes=False,
    )

    result = await tools["balanceChemicalEquation"].handler(
        reactants="Ca()",
        products="Ca",
    )

    assert "error" in result
    assert "Empty groups" in result["error"]


@pytest.mark.asyncio
async def test_chemical_equation_balancer_rejects_malformed_formulae():
    tools = build_tutor_tools(
        user_id=uuid.uuid4(),
        knowledge_svc=MagicMock(),
        has_notes=False,
    )

    result = await tools["balanceChemicalEquation"].handler(
        reactants="H2Oxyz + O2",
        products="H2O",
    )

    assert "error" in result
    assert (
        "Invalid chemical formula" in result["error"]
        or "Unknown chemical element" in result["error"]
    )


def test_code_execution_tool_is_hidden_without_configured_sandbox(monkeypatch):
    from api.core.config import settings

    monkeypatch.setattr(settings, "e2b_api_key", "")
    monkeypatch.setattr(settings, "judge0_api_key", "")
    tools = build_tutor_tools(
        user_id=uuid.uuid4(),
        knowledge_svc=MagicMock(),
        has_notes=False,
    )

    assert "evaluateCode" not in tools


@pytest.mark.parametrize(
    ("curriculum", "grade_level", "expected_stage"),
    [
        ("CBC", "Grade 8", "junior_secondary"),
        ("KCSE", "Form 3", "secondary"),
        ("IGCSE", "Year 8", "lower_secondary"),
        ("TVET", "Diploma Year 2", "tvet"),
        ("College", "Certificate Year 1", "college"),
        ("University", "Year 2", "university"),
    ],
)
def test_curriculum_retrieval_maps_grade_to_compatible_resource_stages(
    curriculum, grade_level, expected_stage
):
    from api.ai.prompts.tutor import education_level_filters

    filters = education_level_filters(curriculum, grade_level)

    assert grade_level in filters
    assert expected_stage in filters


@pytest.mark.parametrize(
    ("grade_level", "expected_stage"),
    [
        ("Artisan", "tvet"),
        ("Certificate Year 1", "college"),
        ("BSc Year 2", "university"),
    ],
)
def test_cbe_stage_is_inferred_only_from_explicit_programme_context(grade_level, expected_stage):
    from api.ai.prompts.tutor import education_level_filters

    assert expected_stage in education_level_filters("CBE", grade_level)


def test_cbe_without_stage_does_not_default_to_primary():
    from api.ai.prompts.tutor import education_level_filters

    assert education_level_filters("CBE", None) == []


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("CBC Kenya", "CBC"),
        ("CBC Curriculum", "CBC"),
        ("Kenya CBE", "CBE"),
        ("Competency-Based Education", "CBE"),
        ("Cambridge IGCSE", "IGCSE"),
        ("Universities", "University"),
        ("University Studies", "University"),
        ("Colleges", "College"),
        ("College Studies", "College"),
        ("Technical and Vocational Education and Training", "TVET"),
        ("KASNEB", "TVET"),
        ("KNEC (TVET)", "TVET"),
        ("City & Guilds", "TVET"),
        ("BSc Computer Science", "BSc Computer Science"),
    ],
)
def test_curriculum_labels_are_normalized_to_supported_profiles(raw, expected):
    from api.ai.prompts.tutor import sanitize_curriculum

    assert sanitize_curriculum(raw) == expected
