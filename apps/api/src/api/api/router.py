"""Centralized FastAPI router registry for GilaniAI."""
from __future__ import annotations
from fastapi import APIRouter
from api.api.v1.admin import router as admin_router
from api.api.v1.admin_account_lifecycle import router as admin_account_lifecycle_router
from api.api.v1.admin_teachers import router as admin_teachers_router
from api.api.v1.auth import router as auth_router
from api.api.v1.chat import router as chat_router
from api.api.v1.communications import router as communications_router
from api.api.v1.health import router as health_router
from api.api.v1.me import router as me_router
from api.api.v1.notes import notes_router
from api.api.v1.notifications import router as notifications_router
from api.api.v1.payments import router as payments_router
from api.api.v1.quizzes import router as quizzes_router
from api.api.v1.rate_limits import router as rate_limits_router
from api.api.v1.resources import admin_resources_router, resources_router
from api.api.v1.revision import router as revision_router
from api.api.v1.school_memberships import admin_router as admin_school_memberships_router
from api.api.v1.school_memberships import student_router as student_school_memberships_router
from api.api.v1.school_memberships import teacher_router as teacher_school_roster_router
from api.api.v1.search import router as search_router
from api.api.v1.settings import router as settings_router
from api.api.v1.study_plans import router as study_plans_router
from api.api.v1.teacher_assignments import student_router as student_assignments_router
from api.api.v1.teacher_assignments import teacher_router as teacher_assignments_router
from api.api.v1.teacher_escalations import router as teacher_escalations_router
from api.api.v1.teacher_onboarding import router as teacher_onboarding_router
from api.api.v1.threads import router as threads_router

api_v1_router = APIRouter(prefix="/v1")
for item in (
    auth_router, me_router, threads_router, chat_router, notes_router, notifications_router,
    quizzes_router, revision_router, study_plans_router, teacher_escalations_router,
    teacher_assignments_router, student_assignments_router, student_school_memberships_router,
    teacher_school_roster_router, admin_school_memberships_router, teacher_onboarding_router,
    payments_router, rate_limits_router, admin_router, admin_account_lifecycle_router,
    admin_teachers_router, communications_router, search_router, settings_router,
    resources_router, admin_resources_router,
):
    api_v1_router.include_router(item)

__all__ = ["api_v1_router", "health_router"]
