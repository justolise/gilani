"""
Unit tests for Phase 6 — Quizzes, Study Planner, and Teacher Escalations.
All services and DB sessions are cleanly stubbed or mocked, testing request validation,
response schema structures, RBAC permissions, and status transitions.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.dependencies import get_current_principal
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.dependencies import get_db
from api.db.models.learning import Quiz, QuizAttempt, StudyPlanItem
from api.main import app
from api.schemas.learning import (
    TeacherEscalationItemResponse,
)

STUDENT_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
TEACHER_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")
QUIZ_ID = uuid.UUID("33333333-3333-3333-3333-333333333333")
PLAN_ID = uuid.UUID("44444444-4444-4444-4444-444444444444")
ITEM_ID = uuid.UUID("55555555-5555-5555-5555-555555555555")
ESCALATION_ID = uuid.UUID("66666666-6666-6666-6666-666666666666")
_NOW = datetime.now(UTC)

_STUDENT_PRINCIPAL = AuthenticatedPrincipal(
    user_id=STUDENT_ID, email="student@gilaniai.com", roles=("student",), status="active"
)

_TEACHER_PRINCIPAL = AuthenticatedPrincipal(
    user_id=TEACHER_ID, email="teacher@gilaniai.com", roles=("teacher",), status="active"
)


def _make_client(principal: AuthenticatedPrincipal = _STUDENT_PRINCIPAL) -> TestClient:
    async def _stub_db():
        session = MagicMock(spec=AsyncSession)
        session.commit = AsyncMock()
        session.flush = AsyncMock()
        session.add = MagicMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_result.scalars.return_value.all.return_value = []
        session.execute = AsyncMock(return_value=mock_result)
        yield session

    app.dependency_overrides = {
        get_db: _stub_db,
        get_current_principal: lambda: principal,
    }
    return TestClient(app, raise_server_exceptions=False)


# ==============================================================================
# 1. Quizzes Tests
# ==============================================================================


class TestQuizzesApi:
    def test_get_quiz_options_returns_defaults(self):
        client = _make_client()
        resp = client.get("/v1/quizzes/options")
        assert resp.status_code == 200
        data = resp.json()
        assert data["plan"] == "free"
        assert "difficulties" in data
        assert data["max_questions"] > 0
        assert data["usage_available"] is False

    def test_list_quizzes_requires_auth(self):
        app.dependency_overrides = {}
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/v1/quizzes")
        assert resp.status_code == 401

    def test_list_quizzes_200(self):
        client = _make_client()
        mock_quiz = Quiz(
            id=QUIZ_ID,
            user_id=STUDENT_ID,
            topic="Chemistry",
            difficulty="medium",
            questions=[
                {"id": "q1", "question": "What is H2O?", "options": ["Water"], "correct_index": 0}
            ],
            created_at=_NOW,
            updated_at=_NOW,
        )
        with patch(
            "api.services.quiz_service.QuizService.list_quizzes",
            new_callable=AsyncMock,
            return_value=([mock_quiz], 1),
        ):
            resp = client.get("/v1/quizzes")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert len(data["quizzes"]) == 1
        assert data["quizzes"][0]["id"] == str(QUIZ_ID)

    def test_generate_quiz_201(self):
        client = _make_client()
        mock_quiz = Quiz(
            id=QUIZ_ID,
            user_id=STUDENT_ID,
            topic="Physics",
            difficulty="medium",
            questions=[
                {"id": "q1", "question": "Newton's law?", "options": ["F=ma"], "correct_index": 0}
            ],
            created_at=_NOW,
            updated_at=_NOW,
        )
        with patch(
            "api.services.quiz_service.QuizService.generate_quiz",
            new_callable=AsyncMock,
            return_value=mock_quiz,
        ):
            resp = client.post(
                "/v1/quizzes",
                json={"topic": "Physics", "difficulty": "medium", "question_count": 1},
            )
        assert resp.status_code == 201
        assert resp.json()["id"] == str(QUIZ_ID)
        assert resp.json()["topic"] == "Physics"

    def test_get_quiz_by_id_200(self):
        client = _make_client()
        mock_quiz = Quiz(
            id=QUIZ_ID,
            user_id=STUDENT_ID,
            topic="Physics",
            difficulty="medium",
            questions=[],
            created_at=_NOW,
            updated_at=_NOW,
        )
        with patch(
            "api.services.quiz_service.QuizService.get_quiz",
            new_callable=AsyncMock,
            return_value=mock_quiz,
        ):
            resp = client.get(f"/v1/quizzes/{QUIZ_ID}")
        assert resp.status_code == 200
        assert resp.json()["id"] == str(QUIZ_ID)

    def test_submit_quiz_attempt_201(self):
        client = _make_client()
        mock_attempt = QuizAttempt(
            id=uuid.uuid4(),
            quiz_id=QUIZ_ID,
            user_id=STUDENT_ID,
            answers={"evaluated": [{"correct": True}]},
            score=100,
            total=1,
            created_at=_NOW,
            updated_at=_NOW,
        )
        with patch(
            "api.services.quiz_service.QuizService.submit_attempt",
            new_callable=AsyncMock,
            return_value=(mock_attempt, [], 1),
        ):
            resp = client.post(
                f"/v1/quizzes/{QUIZ_ID}/attempts",
                json={"answers": [{"question_id": "q1", "selected_index": 0, "topic": "Physics"}]},
            )
        assert resp.status_code == 201
        data = resp.json()
        assert data["score"] == 100
        assert data["total"] == 1
        assert data["attempt_number"] == 1
        assert data["max_attempts"] == 5

    def test_delete_quiz_204(self):
        client = _make_client()
        with patch(
            "api.services.quiz_service.QuizService.delete_quiz",
            new_callable=AsyncMock,
            return_value=None,
        ):
            resp = client.delete(f"/v1/quizzes/{QUIZ_ID}")
        assert resp.status_code == 204


# ==============================================================================
# 2. Study Planner Tests
# ==============================================================================


class TestStudyPlannerApi:
    def test_list_study_plans_requires_auth(self):
        app.dependency_overrides = {}
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/v1/study-plans")
        assert resp.status_code == 401

    def test_list_study_plans_200(self):
        client = _make_client()
        mock_plan = {
            "id": PLAN_ID,
            "user_id": STUDENT_ID,
            "goal": "Score A in Chemistry",
            "exam_date": "2026-12-01",
            "items": [],
            "created_at": _NOW,
        }
        with patch(
            "api.services.study_planner_service.StudyPlannerService.list_plans",
            new_callable=AsyncMock,
            return_value=([mock_plan], 1),
        ):
            resp = client.get("/v1/study-plans")
        assert resp.status_code == 200
        assert resp.json()["total"] == 1

    def test_generate_study_plan_201(self):
        client = _make_client()
        mock_plan = {
            "id": PLAN_ID,
            "user_id": STUDENT_ID,
            "goal": "Score A in Chemistry",
            "exam_date": "2026-12-01",
            "items": [
                {
                    "id": str(ITEM_ID),
                    "scheduled_date": "2026-11-30",
                    "subject": "Chemistry",
                    "topic": "Organic Chemistry",
                    "duration_minutes": 45,
                    "completed": False,
                }
            ],
            "created_at": _NOW,
        }
        with patch(
            "api.services.study_planner_service.StudyPlannerService.generate_plan",
            new_callable=AsyncMock,
            return_value=mock_plan,
        ):
            resp = client.post(
                "/v1/study-plans",
                json={
                    "goal": "Score A in Chemistry",
                    "exam_date": "2026-12-01",
                    "subjects": ["Chemistry"],
                    "daily_hours": 1.5,
                },
            )
        assert resp.status_code == 201
        data = resp.json()
        assert data["id"] == str(PLAN_ID)
        assert len(data["items"]) == 1

    def test_toggle_study_plan_item_200(self):
        client = _make_client()
        mock_item = StudyPlanItem(
            id=ITEM_ID,
            study_plan_id=PLAN_ID,
            user_id=STUDENT_ID,
            scheduled_date=datetime.now().date(),
            subject="Chemistry",
            topic="Organic Chemistry",
            duration_minutes=45,
            completed=True,
            created_at=_NOW,
            updated_at=_NOW,
        )
        with patch(
            "api.services.study_planner_service.StudyPlannerService.toggle_item",
            new_callable=AsyncMock,
            return_value=mock_item,
        ):
            resp = client.patch(f"/v1/study-plans/items/{ITEM_ID}", json={"completed": True})
        assert resp.status_code == 200
        assert resp.json()["completed"] is True

    def test_delete_study_plan_204(self):
        client = _make_client()
        with patch(
            "api.services.study_planner_service.StudyPlannerService.delete_plan",
            new_callable=AsyncMock,
            return_value=None,
        ):
            resp = client.delete(f"/v1/study-plans/{PLAN_ID}")
        assert resp.status_code == 204


# ==============================================================================
# 3. Teacher Escalations Tests
# ==============================================================================


class TestTeacherEscalationsApi:
    def test_teacher_queue_forbids_student_role(self):
        client = _make_client(_STUDENT_PRINCIPAL)
        resp = client.get("/v1/teacher/escalations")
        assert resp.status_code == 403
        assert resp.json()["error"]["code"] == "FORBIDDEN"

    def test_teacher_queue_allows_teacher_role_200(self):
        client = _make_client(_TEACHER_PRINCIPAL)
        TeacherEscalationItemResponse(
            id=ESCALATION_ID,
            conversation_id=uuid.uuid4(),
            user_id=STUDENT_ID,
            student_display_name="Brian Mwangi",
            reviewer_id=None,
            status="open",
            reason="Needs concept clarification",
            created_at=_NOW,
            resolved_at=None,
        )
        with (
            patch(
                "api.api.v1.teacher_escalations.get_authorized_teacher_student_ids",
                new_callable=AsyncMock,
                return_value=set(),
            ),
            patch(
                "api.db.repositories.learning_repository.LearningRepository.list_escalations_for_teacher",
                new_callable=AsyncMock,
                return_value=[],
            ),
        ):
            resp = client.get("/v1/teacher/escalations")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_teacher_reviews_and_resolves_escalation(self):
        client = _make_client(_TEACHER_PRINCIPAL)
        mock_esc = MagicMock()
        mock_esc.id = ESCALATION_ID
        mock_esc.conversation_id = uuid.uuid4()
        mock_esc.user_id = STUDENT_ID
        mock_esc.reviewer_id = TEACHER_ID
        mock_esc.status = "resolved"
        mock_esc.reason = "Needs help"
        mock_esc.created_at = _NOW
        mock_esc.resolved_at = _NOW

        with (
            patch(
                "api.db.repositories.learning_repository.LearningRepository.get_escalation_by_id",
                new_callable=AsyncMock,
                return_value=mock_esc,
            ),
            patch(
                "api.db.repositories.learning_repository.LearningRepository.claim_escalation_for_review",
                new_callable=AsyncMock,
                return_value=mock_esc,
            ),
            patch(
                "api.db.repositories.identity_repository.IdentityRepository.get_profile",
                new_callable=AsyncMock,
                return_value=None,
            ),
        ):
            resp = client.patch(
                f"/v1/teacher/escalations/{ESCALATION_ID}/review",
                json={"status": "resolved", "resolution_note": "Explained quadratic formula"},
            )
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == str(ESCALATION_ID)
        assert data["status"] == "resolved"
        assert data["reviewer_id"] == str(TEACHER_ID)
