from uuid import uuid4

import pytest
from pydantic import ValidationError

from api.core.errors import UnprocessableEntityError
from api.schemas.learning import QuizAnswerCheckRequest, QuizResponse


def test_quiz_response_does_not_expose_answer_key() -> None:
    response = QuizResponse(
        id=uuid4(),
        user_id=uuid4(),
        topic="Algebra",
        difficulty="easy",
        questions=[
            {
                "id": "q1",
                "question": "What is 2 + 2?",
                "options": ["3", "4", "5", "6"],
                "correct_index": 1,
                "explanation": "Two plus two equals four.",
                "correct_answer": "4",
                "answer": "4",
                "correctIndex": 1,
                "topic": "Addition",
            }
        ],
    )

    assert response.questions == [
        {
            "id": "q1",
            "question": "What is 2 + 2?",
            "options": ["3", "4", "5", "6"],
            "topic": "Addition",
        }
    ]


def test_answer_check_rejects_option_index_outside_four_choice_contract() -> None:
    with pytest.raises(ValidationError):
        QuizAnswerCheckRequest(question_id="q1", selected_index=4)


@pytest.mark.asyncio
async def test_submit_attempt_rejects_missing_question_answers() -> None:
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, MagicMock

    from api.services.quiz_service import QuizService

    quiz = SimpleNamespace(
        id=uuid4(),
        topic="Algebra",
        questions=[
            {"id": "q1", "options": ["A", "B", "C", "D"], "correct_index": 1, "topic": "Addition"},
            {
                "id": "q2",
                "options": ["A", "B", "C", "D"],
                "correct_index": 2,
                "topic": "Subtraction",
            },
        ],
    )
    db = MagicMock()
    db.commit = AsyncMock()
    service = QuizService(db)
    service.get_quiz = AsyncMock(return_value=quiz)
    service._quiz_repo.create_attempt = AsyncMock()
    service._revision_service.record_attempt = AsyncMock()

    with pytest.raises(UnprocessableEntityError, match="every question"):
        await service.submit_attempt(
            quiz.id,
            user_id=uuid4(),
            attempt_id=uuid4(),
            answers=[{"question_id": "q1", "selected_index": 1}],
        )

    service._quiz_repo.create_attempt.assert_not_awaited()
    service._revision_service.record_attempt.assert_not_awaited()


def test_answer_check_rejects_boolean_as_an_option_index() -> None:
    with pytest.raises(ValidationError):
        QuizAnswerCheckRequest(question_id="q1", selected_index=True)


@pytest.mark.asyncio
async def test_submit_attempt_rejects_duplicate_question_ids_in_stored_quiz() -> None:
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, MagicMock

    from api.services.quiz_service import QuizService

    quiz = SimpleNamespace(
        id=uuid4(),
        topic="Algebra",
        questions=[
            {"id": "q1", "options": ["A", "B", "C", "D"], "correct_index": 1},
            {"id": "q1", "options": ["A", "B", "C", "D"], "correct_index": 2},
        ],
    )
    service = QuizService(MagicMock())
    service.get_quiz = AsyncMock(return_value=quiz)
    service._quiz_repo.create_attempt = AsyncMock()

    with pytest.raises(UnprocessableEntityError, match="invalid question identifiers"):
        await service.submit_attempt(
            quiz.id,
            user_id=uuid4(),
            attempt_id=uuid4(),
            answers=[{"question_id": "q1", "selected_index": 1}],
        )

    service._quiz_repo.create_attempt.assert_not_awaited()


def test_quiz_attempt_response_does_not_expose_correct_indices_or_hashes() -> None:
    from api.schemas.learning import QuizAttemptResponse

    attempt = QuizAttemptResponse(
        id=uuid4(),
        quiz_id=uuid4(),
        user_id=uuid4(),
        score=50,
        total=2,
        answers={
            "correct_count": 1,
            "weak_topics": ["Algebra"],
            "submission_hash": "private-hash",
            "evaluated": [
                {
                    "question_id": "q1",
                    "selected_index": 1,
                    "correct_index": 1,
                    "correct": True,
                    "correct_answer": "B",
                    "explanation": "Because...",
                    "topic": "Algebra",
                }
            ],
        },
    )
    assert attempt.answers == {
        "correct_count": 1,
        "weak_topics": ["Algebra"],
        "evaluated": [
            {
                "question_id": "q1",
                "selected_index": 1,
                "correct": True,
                "topic": "Algebra",
            }
        ],
    }


@pytest.mark.asyncio
async def test_check_answer_allows_same_selection_but_rejects_changed_selection() -> None:
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, MagicMock

    from api.core.errors import ConflictError
    from api.services.quiz_service import QuizService

    quiz_id = uuid4()
    user_id = uuid4()
    quiz = SimpleNamespace(
        id=quiz_id,
        topic="Algebra",
        questions=[
            {
                "id": "q1",
                "options": ["3", "4", "5", "6"],
                "correct_index": 1,
                "explanation": "Two plus two equals four.",
            }
        ],
    )
    redis = MagicMock()
    redis.set = AsyncMock(return_value=False)
    redis.get = AsyncMock(return_value=b"1")
    service = QuizService(MagicMock(), redis_client=redis)
    service.get_quiz = AsyncMock(return_value=quiz)
    service._quiz_repo.get_attempt_count = AsyncMock(return_value=0)

    attempt_id = uuid4()
    same_answer = await service.check_answer(
        quiz_id, user_id, attempt_id=attempt_id, question_id="q1", selected_index=1
    )
    assert same_answer["correct"] is True

    with pytest.raises(ConflictError, match="already been answered"):
        await service.check_answer(
            quiz_id, user_id, attempt_id=attempt_id, question_id="q1", selected_index=2
        )


@pytest.mark.asyncio
async def test_submit_attempt_requires_checked_answers_before_final_grading() -> None:
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, MagicMock

    from api.core.errors import UnprocessableEntityError
    from api.services.quiz_service import QuizService

    quiz_id = uuid4()
    user_id = uuid4()
    quiz = SimpleNamespace(
        id=quiz_id,
        topic="Algebra",
        questions=[
            {
                "id": "q1",
                "options": ["3", "4", "5", "6"],
                "correct_index": 1,
                "topic": "Addition",
            }
        ],
    )
    redis = MagicMock()
    redis.get = AsyncMock(return_value=None)
    service = QuizService(MagicMock(), redis_client=redis)
    service.get_quiz = AsyncMock(return_value=quiz)
    service._quiz_repo.get_latest_attempt = AsyncMock(return_value=None)
    service._quiz_repo.get_attempt_count = AsyncMock(return_value=0)
    service._quiz_repo.create_attempt = AsyncMock()

    with pytest.raises(UnprocessableEntityError, match="Check every question"):
        await service.submit_attempt(
            quiz_id,
            user_id=user_id,
            attempt_id=uuid4(),
            answers=[{"question_id": "q1", "selected_index": 1}],
        )

    service._quiz_repo.create_attempt.assert_not_awaited()


@pytest.mark.asyncio
async def test_submit_attempt_is_idempotent_and_persists_no_answer_key() -> None:
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, MagicMock

    from api.services.quiz_service import QuizService

    quiz_id = uuid4()
    user_id = uuid4()
    quiz = SimpleNamespace(
        id=quiz_id,
        topic="Algebra",
        questions=[
            {
                "id": "q1",
                "options": ["3", "4", "5", "6"],
                "correct_index": 1,
                "topic": "Addition",
            }
        ],
    )
    attempts = []

    async def get_latest_attempt(*_args):
        return attempts[-1] if attempts else None

    async def create_attempt(**kwargs):
        attempt = SimpleNamespace(
            answers=kwargs["answers"],
            score=kwargs["score"],
            total=kwargs["total"],
        )
        attempts.append(attempt)
        return attempt

    redis = MagicMock()
    redis.get = AsyncMock(return_value=b"1")
    redis.set = AsyncMock(return_value=True)
    redis.delete = AsyncMock()

    db = MagicMock()
    db.commit = AsyncMock()
    db.rollback = AsyncMock()

    service = QuizService(db, redis_client=redis)
    service.get_quiz = AsyncMock(return_value=quiz)
    service._quiz_repo.get_latest_attempt = AsyncMock(side_effect=get_latest_attempt)
    service._quiz_repo.get_attempt_count = AsyncMock(side_effect=lambda *_args: len(attempts))
    service._quiz_repo.create_attempt = AsyncMock(side_effect=create_attempt)
    service._revision_service.record_attempt = AsyncMock()

    attempt_id = uuid4()
    answers = [{"question_id": "q1", "selected_index": 1}]
    first, first_weak_topics, first_number = await service.submit_attempt(
        quiz_id, user_id=user_id, attempt_id=attempt_id, answers=answers
    )
    second, second_weak_topics, second_number = await service.submit_attempt(
        quiz_id, user_id=user_id, attempt_id=attempt_id, answers=answers
    )

    assert first is second
    assert first_number == second_number == 1
    assert first_weak_topics == second_weak_topics == []
    assert first.answers["evaluated"][0]["correct"] is True
    assert "correct_index" not in first.answers["evaluated"][0]
    assert "correct_answer" not in first.answers["evaluated"][0]
    service._quiz_repo.create_attempt.assert_awaited_once()
    # Final submission idempotency is protected by a database row lock, not a TTL lock.
    redis.set.assert_not_awaited()


@pytest.mark.asyncio
async def test_submit_attempt_allows_five_attempts_and_rejects_the_sixth() -> None:
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, MagicMock

    from api.core.errors import ConflictError
    from api.services.quiz_service import QuizService

    quiz_id = uuid4()
    user_id = uuid4()
    quiz = SimpleNamespace(
        id=quiz_id,
        topic="Algebra",
        questions=[
            {
                "id": "q1",
                "options": ["A", "B", "C", "D"],
                "correct_index": 1,
                "topic": "Algebra",
            }
        ],
    )
    attempts = []

    async def get_latest_attempt(*_args):
        return attempts[-1] if attempts else None

    async def create_attempt(**kwargs):
        attempt = SimpleNamespace(
            answers=kwargs["answers"],
            score=kwargs["score"],
            total=kwargs["total"],
        )
        attempts.append(attempt)
        return attempt

    redis = MagicMock()
    redis.get = AsyncMock(side_effect=[b"1", b"1", b"1", b"1", b"1"])
    redis.delete = AsyncMock()
    db = MagicMock()
    db.commit = AsyncMock()
    db.rollback = AsyncMock()

    service = QuizService(db, redis_client=redis)
    service.get_quiz = AsyncMock(return_value=quiz)
    service._quiz_repo.get_latest_attempt = AsyncMock(side_effect=get_latest_attempt)
    service._quiz_repo.get_attempt_count = AsyncMock(side_effect=lambda *_args: len(attempts))
    service._quiz_repo.create_attempt = AsyncMock(side_effect=create_attempt)
    service._revision_service.record_attempt = AsyncMock()

    for attempt_number in range(1, 6):
        attempt, _, returned_number = await service.submit_attempt(
            quiz_id,
            user_id=user_id,
            attempt_id=uuid4(),
            answers=[{"question_id": "q1", "selected_index": 1}],
        )
        assert returned_number == attempt_number
        assert attempt is attempts[-1]

    assert len(attempts) == 5
    with pytest.raises(ConflictError, match="5-attempt limit"):
        await service.submit_attempt(
            quiz_id,
            user_id=user_id,
            attempt_id=uuid4(),
            answers=[{"question_id": "q1", "selected_index": 1}],
        )
    assert len(attempts) == 5
    assert redis.delete.await_count == 5


@pytest.mark.asyncio
async def test_check_answer_uses_separate_locks_for_each_attempt() -> None:
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, MagicMock

    from api.services.quiz_service import QuizService

    quiz_id = uuid4()
    user_id = uuid4()
    quiz = SimpleNamespace(
        id=quiz_id,
        topic="Algebra",
        questions=[
            {
                "id": "q1",
                "options": ["3", "4", "5", "6"],
                "correct_index": 1,
                "explanation": "Two plus two equals four.",
            }
        ],
    )
    redis = MagicMock()
    redis.set = AsyncMock(side_effect=[True, True])
    service = QuizService(MagicMock(), redis_client=redis)
    service.get_quiz = AsyncMock(return_value=quiz)
    service._quiz_repo.get_attempt_count = AsyncMock(return_value=0)

    first_attempt_id = uuid4()
    second_attempt_id = uuid4()
    first = await service.check_answer(
        quiz_id, user_id, attempt_id=first_attempt_id, question_id="q1", selected_index=2
    )
    second = await service.check_answer(
        quiz_id, user_id, attempt_id=second_attempt_id, question_id="q1", selected_index=3
    )

    assert first["selected_index"] == 2
    assert second["selected_index"] == 3
    assert [call.args[0] for call in redis.set.await_args_list] == [
        f"quiz:answer-check:{user_id}:{quiz_id}:{first_attempt_id}:q1",
        f"quiz:answer-check:{user_id}:{quiz_id}:{second_attempt_id}:q1",
    ]


@pytest.mark.asyncio
async def test_check_answer_blocks_a_sixth_attempt_before_revealing_answers() -> None:
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, MagicMock

    from api.core.errors import ConflictError
    from api.services.quiz_service import QuizService

    quiz_id = uuid4()
    user_id = uuid4()
    quiz = SimpleNamespace(
        id=quiz_id,
        topic="Algebra",
        questions=[
            {
                "id": "q1",
                "options": ["3", "4", "5", "6"],
                "correct_index": 1,
                "explanation": "Two plus two equals four.",
            }
        ],
    )
    redis = MagicMock()
    redis.set = AsyncMock()
    service = QuizService(MagicMock(), redis_client=redis)
    service.get_quiz = AsyncMock(return_value=quiz)
    service._quiz_repo.get_attempt_count = AsyncMock(return_value=5)

    with pytest.raises(ConflictError, match="5-attempt limit"):
        await service.check_answer(
            quiz_id,
            user_id,
            attempt_id=uuid4(),
            question_id="q1",
            selected_index=1,
        )

    redis.set.assert_not_awaited()
