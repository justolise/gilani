from uuid import uuid4

import pytest
from pydantic import ValidationError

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
