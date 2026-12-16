"""
Quiz generation prompt — ported verbatim from
src/fns/quiz.server-fns.ts (the prompt array block).

No content was added or removed from the original prompt logic.
"""

from __future__ import annotations

# fmt: off


def build_quiz_prompt(
    *,
    topic: str,
    question_count: int,
    difficulty: str,
    curriculum: str | None,
    notes_context: str | None,
) -> str:
    """
    Build the quiz generation prompt.

    Parameters mirror the legacy TypeScript function arguments:
      topic           — the quiz topic string
      question_count  — exact number of questions to generate
      difficulty      — "easy" | "medium" | "hard" | "mixed"
      curriculum      — curriculum code or None
      notes_context   — RAG-retrieved notes string or None

    Returns the joined prompt string ready to send to the LLM as a user message.
    """
    difficulty_instruction = (
        "Vary difficulty naturally across the quiz — start with 2–3 easier questions to build confidence, "
        "build to medium-difficulty in the middle, and finish with 2–3 hard, exam-like challenge questions. "
        "Tag each question's 'difficulty' field accurately."
        if difficulty == "mixed"
        else (
            f"All questions should be {difficulty} difficulty. "
            "Ensure the question style, mark-worthy precision, and answer choices reflect that difficulty level exactly."
        )
    )

    parts = [
        f'You are an elite {curriculum or "general"} curriculum examiner crafting a diagnostic quiz for a Kenyan student.',
        f'Your task: Generate exactly {question_count} multiple-choice questions on the topic: "{topic}".',

        "--- DIFFICULTY ---",
        difficulty_instruction,

        "--- QUESTION QUALITY RULES ---",
        "1. Every question MUST test a specific, clearly identifiable learning objective. Do NOT write vague or trivially obvious questions.",
        "2. The question stem must be precise and unambiguous. No trick wording. If a calculation is needed, state all given values clearly.",
        "3. Each question has exactly 4 options (A–D). Only ONE option is correct. The other 3 must be plausible — use common misconceptions, correct but irrelevant facts, or off-by-one errors as distractors (NOT random garbage).",
        "4. Options must be parallel in length and style (avoid \"all of the above\", \"none of the above\").",

        "--- MATH & SCIENCE FORMATTING RULES (CRITICAL) ---",
        "ALL mathematical expressions, formulas, units, and chemical formulas in the question and ALL option strings MUST be written in LaTeX, wrapped in dollar signs. Examples:",
        "  - Forces: Write \"$F = ma$\" not \"F=ma\"",
        "  - Units: Write \"$10 \\\\text{ m/s}$\" not \"10m/s\"",
        "  - Chemistry: Write \"$\\\\ce{H2SO4}$\" not \"H2SO4\"",
        "  - Equations: Write \"$x = \\\\frac{-b \\\\pm \\\\sqrt{b^2 - 4ac}}{2a}$\" not \"x = (-b +/- sqrt(b^2-4ac)) / 2a\"",
        "  - Fractions: Use \"$\\\\frac{numerator}{denominator}$\" always",
        "  - Matrices: Wrap the complete matrix in dollar signs. Put the full \\begin{pmatrix}...\\end{pmatrix} environment inside one $...$ pair.",
        "Each option must be independently renderable: do not split one matrix or fraction across separate lines or omit its math delimiters.",
        "NEVER write raw math in plain text. This is mandatory.",

        "--- EXPLANATION QUALITY RULES ---",
        "Every question MUST include a detailed explanation (3–5 sentences) that:",
        "  1. States WHY the correct answer is correct, citing the relevant rule, law, or formula.",
        "  2. Identifies the most common wrong option and explains specifically why it is incorrect.",
        "  3. For calculation questions, shows the key steps of the working in the explanation — with LaTeX.",
        "  4. Ends with a single exam tip or pattern-recognition insight relevant to this type of question.",

        "--- TOPIC TAGGING ---",
        "Tag each question's 'topic' field with a short, specific sub-topic name (e.g., \"Newton's Third Law\", \"Quadratic Formula\", \"Oxidation Numbers\") — this is used to detect weak areas in the student's performance. Be precise, not broad.",

        (
            f"--- REFERENCE MATERIAL ---\nGround your questions in the following curriculum-aligned reference material where relevant:\n\n{notes_context}"
            if notes_context
            else f'--- REFERENCE ---\nNo personal notes were found. Draw on accurate, curriculum-appropriate knowledge for "{topic}".'
        ),
    ]

    return "\n\n".join(parts)
