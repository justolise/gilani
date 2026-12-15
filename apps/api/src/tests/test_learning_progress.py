from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

from api.services.learning_progress import build_quiz_progress


def _attempt(*, score: int, total: int, evaluated: list[dict]) -> SimpleNamespace:
    return SimpleNamespace(
        quiz_id=uuid4(),
        score=score,
        total=total,
        answers={"evaluated": evaluated},
        created_at=datetime.now(UTC),
    )


def test_empty_progress_has_no_scores_or_topics() -> None:
    result = build_quiz_progress([])

    assert result == {
        "attempts_count": 0,
        "average_score": None,
        "latest_score": None,
        "questions_answered": 0,
        "correct_answers": 0,
        "topic_performance": [],
        "recent_attempts": [],
    }


def test_progress_aggregates_scores_and_flags_repeated_topic_difficulty() -> None:
    attempt = _attempt(
        score=50,
        total=4,
        evaluated=[
            {"topic": "Algebra", "correct": False},
            {"topic": "Algebra", "correct": False},
            {"topic": "Algebra", "correct": True},
            {"topic": "Geometry", "correct": True},
        ],
    )

    result = build_quiz_progress([(attempt, "Mathematics")])

    assert result["attempts_count"] == 1
    assert result["average_score"] == 50
    assert result["latest_score"] == 50
    assert result["questions_answered"] == 4
    assert result["correct_answers"] == 2
    assert result["topic_performance"] == [
        {
            "topic": "Algebra",
            "questions_answered": 3,
            "correct_answers": 1,
            "accuracy": 33.3,
            "needs_review": True,
        },
        {
            "topic": "Geometry",
            "questions_answered": 1,
            "correct_answers": 1,
            "accuracy": 100.0,
            "needs_review": False,
        },
    ]
    assert result["recent_attempts"][0]["topic"] == "Mathematics"


def test_one_missed_question_is_not_enough_to_flag_a_topic() -> None:
    attempt = _attempt(
        score=0,
        total=1,
        evaluated=[{"topic": "Cell division", "correct": False}],
    )

    result = build_quiz_progress([(attempt, "Biology")])

    assert result["topic_performance"][0]["accuracy"] == 0
    assert result["topic_performance"][0]["needs_review"] is False
