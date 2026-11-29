"""
Unit tests for reusable JWTGuard, RoleGuard, and @has_roles RBAC decorator.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient

from api.auth.guards import (
    RoleGuard,
    has_roles,
    require_admin,
    require_student,
    require_teacher,
)
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.errors import ForbiddenError, register_exception_handlers

TEST_USER_ID = uuid.UUID("77777777-7777-7777-7777-777777777777")


def _make_principal(roles: tuple[str, ...]) -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(
        user_id=TEST_USER_ID,
        email="user@test.com",
        roles=roles,
        status="active",
    )


# ---------------------------------------------------------------------------
# 1. RoleGuard Unit Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_role_guard_allows_matching_role():
    guard = RoleGuard("teacher")
    teacher = _make_principal(("teacher",))
    res = await guard(principal=teacher)
    assert res == teacher


@pytest.mark.asyncio
async def test_role_guard_allows_admin_bypass():
    guard = RoleGuard("teacher")
    admin = _make_principal(("admin",))
    res = await guard(principal=admin)
    assert res == admin


@pytest.mark.asyncio
async def test_role_guard_rejects_insufficient_role():
    guard = RoleGuard("teacher")
    student = _make_principal(("student",))
    with pytest.raises(ForbiddenError) as exc_info:
        await guard(principal=student)
    assert "Insufficient permissions" in str(exc_info.value)


@pytest.mark.asyncio
async def test_require_convenience_guards():
    student = _make_principal(("student",))
    teacher = _make_principal(("teacher",))
    admin = _make_principal(("admin",))

    # require_student allows student, teacher, admin
    assert await require_student(principal=student) == student
    assert await require_student(principal=teacher) == teacher
    assert await require_student(principal=admin) == admin

    # require_teacher allows teacher, admin; rejects student
    assert await require_teacher(principal=teacher) == teacher
    assert await require_teacher(principal=admin) == admin
    with pytest.raises(ForbiddenError):
        await require_teacher(principal=student)

    # require_admin strictly allows admin; rejects teacher and student
    assert await require_admin(principal=admin) == admin
    with pytest.raises(ForbiddenError):
        await require_admin(principal=teacher)
    with pytest.raises(ForbiddenError):
        await require_admin(principal=student)


# ---------------------------------------------------------------------------
# 2. @has_roles Decorator Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_has_roles_decorator_execution():
    @has_roles("teacher", "admin")
    async def restricted_action(principal: AuthenticatedPrincipal, data: str) -> str:
        return f"success: {data} by {principal.roles}"

    teacher = _make_principal(("teacher",))
    admin = _make_principal(("admin",))
    student = _make_principal(("student",))

    # Allowed
    res_teacher = await restricted_action(principal=teacher, data="escalation")
    assert "success: escalation" in res_teacher

    res_admin = await restricted_action(principal=admin, data="escalation")
    assert "success: escalation" in res_admin

    # Forbidden
    with pytest.raises(ForbiddenError):
        await restricted_action(principal=student, data="escalation")

    # Missing principal
    with pytest.raises(ForbiddenError):
        await restricted_action(principal=None, data="escalation")  # type: ignore


# ---------------------------------------------------------------------------
# 3. Route-Level RBAC Enforcement Tests
# ---------------------------------------------------------------------------


def test_route_level_rbac_integration():
    test_app = FastAPI()
    register_exception_handlers(test_app)
    router = APIRouter()

    @router.get("/student/resource", dependencies=[Depends(require_student)])
    def student_view():
        return {"status": "ok", "area": "student"}

    @router.get("/teacher/resource", dependencies=[Depends(require_teacher)])
    def teacher_view():
        return {"status": "ok", "area": "teacher"}

    @router.get("/admin/resource", dependencies=[Depends(require_admin)])
    def admin_view():
        return {"status": "ok", "area": "admin"}

    test_app.include_router(router)

    student = _make_principal(("student",))

    # Test as Student
    test_app.dependency_overrides[require_student] = lambda: student
    test_app.dependency_overrides[require_teacher] = lambda: (_ for _ in ()).throw(
        ForbiddenError("Forbidden")
    )
    test_app.dependency_overrides[require_admin] = lambda: (_ for _ in ()).throw(
        ForbiddenError("Forbidden")
    )

    client = TestClient(test_app, raise_server_exceptions=False)
    resp_student = client.get("/student/resource")
    assert resp_student.status_code == 200

    resp_teacher_forbidden = client.get("/teacher/resource")
    assert resp_teacher_forbidden.status_code == 403

    resp_admin_forbidden = client.get("/admin/resource")
    assert resp_admin_forbidden.status_code == 403
