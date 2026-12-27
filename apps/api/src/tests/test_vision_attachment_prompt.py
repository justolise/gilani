"""Regression tests for maths and diagram recognition guidance in the tutor prompt."""

from api.ai.prompts.tutor import STATIC_SYSTEM_PROMPT


def test_tutor_prompt_requires_faithful_math_image_transcription() -> None:
    assert "Interpreting Uploaded Mathematics & Diagram Images" in STATIC_SYSTEM_PROMPT
    assert "fractions, fraction bars, roots, powers, indices" in STATIC_SYSTEM_PROMPT
    assert "write [unclear] rather than choosing one" in STATIC_SYSTEM_PROMPT


def test_tutor_prompt_requires_grounded_graph_and_diagram_reading() -> None:
    assert "identify each axis, axis direction, scale, tick marks" in STATIC_SYSTEM_PROMPT
    assert "do not infer measurements merely from how a drawing looks" in STATIC_SYSTEM_PROMPT
    assert "ask for a clearer image or a close-up instead of guessing" in STATIC_SYSTEM_PROMPT
