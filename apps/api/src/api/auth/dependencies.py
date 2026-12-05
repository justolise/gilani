"""
Authentication dependencies and guards re-export module.

Maintains backward-compatibility with all existing imports while
exposing the modern JWTGuard, RoleGuard, and RBAC decorators.
"""

from __future__ import annotations

from api.auth.guards import (
    JWTGuard,
    RoleGuard,
    get_current_principal,
    get_token_verifier,
    has_roles,
    jwt_guard,
    require_admin,
    require_roles,
    require_student,
    require_teacher,
    verify_cron_secret,
)
from api.auth.provisioning import AuthenticatedPrincipal

__all__ = [
    "AuthenticatedPrincipal",
    "JWTGuard",
    "RoleGuard",
    "get_current_principal",
    "get_token_verifier",
    "has_roles",
    "jwt_guard",
    "require_admin",
    "require_roles",
    "require_student",
    "require_teacher",
    "verify_cron_secret",
]
