"""Unit tests for Pint unit conversion, NumPy numerical tool, and RAG eval helpers."""

from __future__ import annotations

import uuid
from unittest.mock import MagicMock

import pytest

from api.ai.evals.rag_eval import RAG_EVAL_CASES, evaluate_context_coverage
from api.ai.tools.tutor_tools import build_tutor_tools


@pytest.mark.asyncio
async def test_convert_units_with_pint_and_compound_units():
    tools = build_tutor_tools(user_id=uuid.uuid4(), knowledge_svc=MagicMock(), has_notes=False)
    res_vol = await tools["convertUnits"].handler(value=250, from_unit="cm3", to_unit="dm3")
    assert res_vol["result"] == 0.25

    res_speed = await tools["convertUnits"].handler(value=72, from_unit="km/h", to_unit="m/s")
    assert res_speed["result"] == 20.0

    res_density = await tools["convertUnits"].handler(
        value=1000, from_unit="kg/m^3", to_unit="g/cm^3"
    )
    assert res_density["result"] == 1.0


@pytest.mark.asyncio
async def test_compute_numerical_statistics():
    tools = build_tutor_tools(user_id=uuid.uuid4(), knowledge_svc=MagicMock(), has_notes=False)
    res_mean = await tools["computeNumerical"].handler(operation="mean", values=[10, 20, 30])
    assert res_mean["result"] == 20.0

    res_bounds = await tools["computeNumerical"].handler(operation="min_max", values=[4, 9, 2])
    assert res_bounds == {"min": 2.0, "max": 9.0}


def test_rag_eval_cases_coverage():
    case = RAG_EVAL_CASES[0]
    score = evaluate_context_coverage(
        "The Haber process uses an iron catalyst at 450 °C and 200 atm.",
        case,
    )
    assert score == 1.0
