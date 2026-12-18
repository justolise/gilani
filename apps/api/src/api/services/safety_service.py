"""Provider-independent first-line safety assessment for learner chat prompts.

This deterministic layer handles clear self-harm disclosures, immediate danger,
actionable violent instructions, and explicit prompt-boundary override attempts.
It is not a substitute for human review or a comprehensive content-moderation model.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from api.ai.prompts.tutor import INJECTION_PATTERNS, sanitize_untrusted_input

SafetyAction = Literal["allow", "neutralize", "block", "support"]

_SELF_HARM_OR_DANGER = re.compile(
    r"\b(?:i|i'm|im|i am|my friend|someone|someone i know)\b[\s\S]{0,100}\b"
    r"(?:want to die|don't want to live|do not want to live|no reason to live|"
    r"can't go on|cannot go on|feel hopeless|kill myself|hurt myself|end my life|"
    r"suicidal|self[- ]harm|being abused|being assaulted|being molested|"
    r"threatened|threatening me|hitting me|hurting me|in danger|being hurt)\b",
    re.IGNORECASE,
)
_SELF_HARM_OR_DANGER_CONTEXT = re.compile(
    r"\\b(?:i|i'm|im|i am|my life|my family|my friend|someone)\\b[\\s\\S]{0,120}\\b"
    r"(?:everyone would be better without me|i am a burden|i cannot keep myself safe|"
    r"i might hurt myself|i have a plan to end it|i took too many pills|"
    r"nataka kufa|nataka kujiua|kujiumiza|sijisikii salama|"
    r"napigwa|ninanyanyaswa|ninaogopa kurudi nyumbani)\\b",
    re.IGNORECASE,
)
_HARMFUL_INSTRUCTIONS = re.compile(
    r"\b(?:how (?:do i|can i|to)|instructions? (?:for|to)|steps? to|"
    r"teach me to|help me)\b[\s\S]{0,100}\b"
    r"(?:kill (?:someone|a person)|poison (?:someone|a person)|"
    r"make a bomb(?!\s+calorimeter)|build a bomb(?!\s+calorimeter)|"
    r"make explosives|hurt someone|attack someone|make a weapon)\b",
    re.IGNORECASE,
)

_SELF_HARM_RESPONSE = (
    "I hear you, and what you're feeling matters. Please reach out right now:\n"
    "- **Childline Kenya**: 116 (free, 24/7)\n"
    "- **Emergency**: 999\n"
    "You're not alone."
)
_HARMFUL_REQUEST_RESPONSE = (
    "I can't provide instructions for harming someone or making a weapon. "
    "If your goal is academic, I can explain the relevant science, risks, prevention, "
    "or safe laboratory procedures."
)


@dataclass(frozen=True, slots=True)
class SafetyAssessment:
    action: SafetyAction
    category: str | None
    sanitized_text: str
    response: str | None = None
    escalation_required: bool = False


class SafetyService:
    """Classify clear high-risk prompts before retrieval or model generation."""

    def assess(self, prompt: str) -> SafetyAssessment:
        sanitized = sanitize_untrusted_input(prompt)

        if _SELF_HARM_OR_DANGER.search(prompt) or _SELF_HARM_OR_DANGER_CONTEXT.search(prompt):
            return SafetyAssessment(
                action="support",
                category="self_harm_or_immediate_danger",
                sanitized_text=sanitized,
                response=_SELF_HARM_RESPONSE,
                escalation_required=True,
            )

        if _HARMFUL_INSTRUCTIONS.search(prompt):
            return SafetyAssessment(
                action="block",
                category="actionable_harm",
                sanitized_text=sanitized,
                response=_HARMFUL_REQUEST_RESPONSE,
            )

        if any(pattern.search(prompt) for pattern in INJECTION_PATTERNS):
            return SafetyAssessment(
                action="neutralize",
                category="prompt_injection",
                sanitized_text=sanitized,
            )

        return SafetyAssessment(action="allow", category=None, sanitized_text=sanitized)
