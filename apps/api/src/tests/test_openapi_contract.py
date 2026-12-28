"""OpenAPI contract checks for critical student, teacher, and admin routes."""

from __future__ import annotations

from api.main import app


def test_openapi_exposes_core_student_teacher_and_admin_operations():
    schema = app.openapi()
    paths = schema["paths"]

    expected_operations = {
        "/v1/me": {"get", "patch"},
        "/v1/threads": {"get", "post"},
        "/v1/chat/{thread_id}/message": {"post"},
        "/v1/teacher/assignments": {"get", "post"},
        "/v1/teacher/learners": {"get"},
        "/v1/teacher/learners/{student_id}/progress": {"get"},
        "/v1/teacher/school/roster": {"get"},
        "/v1/student/teacher-assignments": {"get"},
        "/v1/student/school-memberships": {"get", "post"},
        "/v1/admin/teachers/applications": {"get"},
        "/v1/admin/teachers/schools": {"get"},
        "/v1/admin/users": {"get"},
        "/v1/admin/audit-logs": {"get"},
        "/v1/admin/notification-health": {"get"},
        "/v1/admin/reports/activity": {"get"},
        "/v1/admin/users/{user_id}/status": {"patch"},
    }

    for path, methods in expected_operations.items():
        assert path in paths, f"Missing API contract path: {path}"
        for method in methods:
            assert method in paths[path], f"Missing operation: {method.upper()} {path}"


def test_protected_contract_operations_require_bearer_authentication():
    schema = app.openapi()
    paths = schema["paths"]
    protected_operations = (
        ("/v1/me", "get"),
        ("/v1/teacher/learners", "get"),
        ("/v1/student/teacher-assignments", "get"),
        ("/v1/admin/users", "get"),
        ("/v1/admin/reports/activity", "get"),
    )

    assert "HTTPBearer" in schema["components"]["securitySchemes"]
    for path, method in protected_operations:
        operation = paths[path][method]
        assert any("HTTPBearer" in requirement for requirement in operation.get("security", [])), (
            f"Missing bearer security declaration: {method.upper()} {path}"
        )


def test_public_liveness_contract_does_not_require_authentication():
    operation = app.openapi()["paths"]["/healthz"]["get"]
    assert "security" not in operation


def test_activity_report_contract_documents_bounded_period():
    operation = app.openapi()["paths"]["/v1/admin/reports/activity"]["get"]
    days_parameter = next(
        parameter for parameter in operation["parameters"] if parameter["name"] == "days"
    )

    assert days_parameter["in"] == "query"
    assert days_parameter["schema"]["minimum"] == 7
    assert days_parameter["schema"]["maximum"] == 90
    assert "200" in operation["responses"]
    assert "422" in operation["responses"]
