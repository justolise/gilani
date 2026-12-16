"""
Study planner generation prompt — ported verbatim from
src/fns/planner.server-fns.ts (the prompt array block).

No content was added or removed from the original prompt logic.
"""

from __future__ import annotations

# fmt: off


def build_planner_prompt(
    *,
    exam_name: str,
    subjects: str,
    date_instruction: str,
    hours_per_day: float,
    curriculum: str | None,
    weak_topics_context: str | None,
) -> str:
    """
    Build the study planner generation prompt.

    Parameters mirror the legacy TypeScript function arguments:
      exam_name           — target exam or goal string
      subjects            — subjects and topics string
      date_instruction    — instructions on date span and exam timeline
      hours_per_day       — daily study budget in hours
      curriculum          — curriculum code or None
      weak_topics_context — context regarding student's weak topics or None
    """
    daily_minutes = round(hours_per_day * 60)

    parts = [
        f'You are an elite {curriculum or "general"} curriculum study coach creating a personalised day-by-day study schedule for a Kenyan student.',

        "--- GOAL ---",
        f'Exam / goal: "{exam_name}".',
        date_instruction,

        "--- SUBJECTS & TOPICS ---",
        f"Subjects and topics to cover: {subjects}.",

        "--- TIME BUDGET ---",
        f"The student can realistically study about {hours_per_day} hour(s) per day. Keep each day's total durationMinutes within that budget ({daily_minutes} minutes/day). Some days may be lighter (rest, review), but NEVER exceed 1.5× the daily budget in total on any single day.",

        "--- TASK QUALITY RULES ---",
        "When a topic or task contains mathematics, wrap every expression in $...$ or $...$. Never emit raw LaTeX commands or split an expression across JSON lines.",
        "Each item's 'task' field MUST be a specific, concrete, actionable study instruction. Bad examples: \"Study algebra\", \"Review chemistry\". Good examples:",
        "  - \"Complete 10 past-paper questions on factorising quadratics. Focus on the difference of two squares pattern.\"",
        "  - \"Make a summary table of all 20 standard amino acids: name, abbreviation, and functional group. Then test yourself without looking.\"",
        "  - \"Derive Newton's second law from first principles, then solve 5 problems using $F = ma$ with varying unknowns.\"",
        "Be this specific. Every task should be completable and measurable within the stated duration.",

        "--- SPACED REPETITION & PROGRESSION ---",
        "1. Spread topics across days — do NOT block all of one subject together. Interleave subjects.",
        "2. Revisit high-priority topics at least twice: once for initial learning, once for review/practice 3–5 days later.",
        "3. As the exam approaches, shift from new-content sessions to exam-practice, past-paper, and timed-test sessions.",
        "4. Leave the final 1–2 days before the exam for light review only — no new content. Mark these as priority: \"low\".",

        "--- PRIORITY SYSTEM ---",
        "Set priority based on a combination of: (1) how much the topic is likely to be tested, (2) how difficult it is, and (3) how little time is left.",
        "  - high: critical exam topics, topics the student has struggled with, topics appearing in final weeks",
        "  - medium: important but not the highest-weight topics, mid-plan sessions",
        "  - low: revision sessions, rest/catch-up days, final review days",

        (
            weak_topics_context
            or "No prior quiz history is available — prioritize based on typical exam weightings for the subject."
        ),

        "--- OUTPUT FORMAT ---",
        "Every item MUST have: date (YYYY-MM-DD within the plan span), subject (short name), topic (specific sub-topic), task (detailed actionable instruction as above), durationMinutes (integer, 15–240), priority (low/medium/high).",
        "Sort items by date ascending. Cover all stated subjects proportionally across the full plan.",
    ]

    return "\n\n".join(parts)
