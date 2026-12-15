"""Build learner-facing progress summaries from persisted quiz attempts."""

from __future__ import annotations

from collections import defaultdict
from typing import Any
from uuid import UUID


def build_quiz_progress(rows: list[tuple[Any, str]]) -> dict[str, Any]:
    """Aggregate recent attempts without exposing quiz answers or correct options.

    Topic weakness is flagged only after at least three question responses, so
    one missed question does not label a learner as weak in a topic.
    """
    attempts_count = len(rows)
    if not rows:
        return {
            "attempts_count": 0,
            "average_score": None,
            "latest_score": None,
            "questions_answered": 0,
            "correct_answers": 0,
            "topic_performance": [],
            "recent_attempts": [],
        }

    topic_stats: dict[str, dict[str, int]] = defaultdict(
        lambda: {"questions_answered": 0, "correct_answers": 0}
    )
    score_total = 0
    questions_answered = 0
    correct_answers = 0
    recent_attempts: list[dict[str, Any]] = []

    for attempt, quiz_topic in rows:
        score_total += int(attempt.score)
        answers = attempt.answers if isinstance(attempt.answers, dict) else {}
        evaluated = answers.get("evaluated", [])
        if isinstance(evaluated, list):
            for answer in evaluated:
                if not isinstance(answer, dict):
                    continue
                topic = str(answer.get("topic") or quiz_topic).strip()
                if not topic:
                    continue
                is_correct = answer.get("correct") is True
                stats = topic_stats[topic]
                stats["questions_answered"] += 1
                stats["correct_answers"] += int(is_correct)
                questions_answered += 1
                correct_answers += int(is_correct)

        created_at = getattr(attempt, "created_at", None)
        recent_attempts.append(
            {
                "quiz_id": attempt.quiz_id,
                "topic": quiz_topic,
                "score": int(attempt.score),
                "total": int(attempt.total),
                "created_at": created_at,
            }
        )

    topic_performance = []
    for topic, stats in topic_stats.items():
        answered = stats["questions_answered"]
        correct = stats["correct_answers"]
        accuracy = round((correct / answered) * 100, 1) if answered else 0.0
        topic_performance.append(
            {
                "topic": topic,
                "questions_answered": answered,
                "correct_answers": correct,
                "accuracy": accuracy,
                "needs_review": answered >= 3 and accuracy < 70,
            }
        )

    topic_performance.sort(key=lambda item: (item["accuracy"], -item["questions_answered"]))
    recent_attempts = recent_attempts[:8]

    return {
        "attempts_count": attempts_count,
        "average_score": round(score_total / attempts_count, 1),
        "latest_score": int(rows[0][0].score),
        "questions_answered": questions_answered,
        "correct_answers": correct_answers,
        "topic_performance": topic_performance[:8],
        "recent_attempts": recent_attempts,
    }
