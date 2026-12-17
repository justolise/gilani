"""RAG faithfulness and curriculum alignment evaluation scaffolding (Ragas / DeepEval ready)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RagEvalCase:
    """Single RAG evaluation case across GilaniAI's supported curriculums."""

    id: str
    curriculum: str
    question: str
    retrieved_contexts: tuple[str, ...]
    expected_grounding_terms: tuple[str, ...]


RAG_EVAL_CASES: tuple[RagEvalCase, ...] = (
    RagEvalCase(
        id="rag-kcse-chem-01",
        curriculum="KCSE",
        question="What are the industrial conditions for the Haber process?",
        retrieved_contexts=(
            "In the Haber process, nitrogen and hydrogen react over an iron catalyst at "
            "450 °C and 200 atm to produce ammonia.",
        ),
        expected_grounding_terms=("iron", "450", "200"),
    ),
    RagEvalCase(
        id="rag-cbc-sci-01",
        curriculum="CBC",
        question="Explain why plants wilt when placed in concentrated salt solution.",
        retrieved_contexts=(
            "Water moves out of plant cells by osmosis across a semipermeable membrane "
            "into the hypertonic salt solution, causing plasmolysis and wilting.",
        ),
        expected_grounding_terms=("osmosis", "semipermeable", "plasmolysis"),
    ),
    RagEvalCase(
        id="rag-igcse-phys-01",
        curriculum="IGCSE",
        question="How does resistance change in a filament lamp as current rises?",
        retrieved_contexts=(
            "As current increases in a filament lamp, temperature rises and lattice ion "
            "vibrations increase, causing electrical resistance to increase.",
        ),
        expected_grounding_terms=("temperature", "resistance", "increase"),
    ),
)


def evaluate_context_coverage(answer: str, case: RagEvalCase) -> float:
    """Deterministic lexical grounding score (0.0 - 1.0) usable offline without LLM keys."""
    lower = answer.lower()
    if not case.expected_grounding_terms:
        return 1.0
    hits = sum(1 for term in case.expected_grounding_terms if term.lower() in lower)
    return hits / len(case.expected_grounding_terms)
