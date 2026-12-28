from __future__ import annotations

import asyncio
import os
import uuid
from datetime import UTC, datetime
from unittest.mock import patch

import pytest
from sqlalchemy import delete, or_, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from api.api.v1.admin import update_user_role
from api.auth.provisioning import AuthenticatedPrincipal
from api.core.errors import ForbiddenError
from api.db.models.audit import AuditLog
from api.db.models.identity import Role, User, UserRole, UserRoleHistory
from api.db.session import set_rls_user_context
from api.schemas.admin import UpdateUserRoleRequest

pytestmark = pytest.mark.integration


def _live_database_url() -> str | None:
    url = os.getenv("INTEGRATION_DATABASE_URL")
    if not url:
        return None
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+asyncpg://", 1)
    return url


@pytest.mark.asyncio
async def test_concurrent_admin_demotions_cannot_use_a_stale_admin_principal():
    db_url = _live_database_url()
    if not db_url:
        pytest.skip("No INTEGRATION_DATABASE_URL configured; skipping admin role RLS test.")

    engine = create_async_engine(db_url, pool_pre_ping=True)
    first_admin_id = uuid.uuid4()
    second_admin_id = uuid.uuid4()
    admin_ids = [first_admin_id, second_admin_id]
    now = datetime.now(UTC)

    try:
        async with AsyncSession(engine, expire_on_commit=False) as setup:
            await setup.execute(
                pg_insert(Role)
                .values(
                    [
                        {"key": "admin", "description": "Platform administrator account"},
                        {"key": "student", "description": "Learner account"},
                    ]
                )
                .on_conflict_do_nothing(index_elements=[Role.key])
            )
            setup.add_all(
                [
                    User(
                        id=first_admin_id,
                        email=f"{first_admin_id}@admin-role-test.local",
                        status="active",
                        email_verified_at=now,
                    ),
                    User(
                        id=second_admin_id,
                        email=f"{second_admin_id}@admin-role-test.local",
                        status="active",
                        email_verified_at=now,
                    ),
                ]
            )
            await setup.flush()
            setup.add_all(
                [
                    UserRole(
                        id=uuid.uuid4(),
                        user_id=first_admin_id,
                        role_key="admin",
                        created_at=now,
                        updated_at=now,
                    ),
                    UserRole(
                        id=uuid.uuid4(),
                        user_id=second_admin_id,
                        role_key="admin",
                        created_at=now,
                        updated_at=now,
                    ),
                ]
            )
            await setup.commit()

        async def demote_other_admin(actor_id: uuid.UUID, target_id: uuid.UUID):
            async with AsyncSession(engine, expire_on_commit=False) as session:
                await session.execute(text("SET LOCAL ROLE gilani_runtime"))
                await set_rls_user_context(session, actor_id)
                principal = AuthenticatedPrincipal(
                    user_id=actor_id,
                    email=f"{actor_id}@admin-role-test.local",
                    roles=("admin",),
                    status="active",
                )
                try:
                    return await update_user_role(
                        target_id,
                        UpdateUserRoleRequest(
                            role="student",
                            reason="Concurrent administrator role transition test.",
                        ),
                        principal=principal,
                        db=session,
                    )
                except Exception as exc:
                    await session.rollback()
                    return exc

        with patch("api.api.v1.admin.invalidate_principal_cache"):
            results = await asyncio.gather(
                demote_other_admin(first_admin_id, second_admin_id),
                demote_other_admin(second_admin_id, first_admin_id),
            )

        successes = [result for result in results if not isinstance(result, Exception)]
        failures = [result for result in results if isinstance(result, Exception)]
        assert len(successes) == 1
        assert len(failures) == 1
        assert isinstance(failures[0], ForbiddenError)
        assert "Administrator access is no longer active" in failures[0].message

        async with AsyncSession(engine, expire_on_commit=False) as verify:
            active_admin_ids = (
                (
                    await verify.execute(
                        select(UserRole.user_id).where(
                            UserRole.user_id.in_(admin_ids),
                            UserRole.role_key == "admin",
                            UserRole.revoked_at.is_(None),
                        )
                    )
                )
                .scalars()
                .all()
            )
            assert len(active_admin_ids) == 1

            history_count = (
                (
                    await verify.execute(
                        select(UserRoleHistory.id).where(
                            UserRoleHistory.user_id.in_(admin_ids),
                        )
                    )
                )
                .scalars()
                .all()
            )
            assert len(history_count) == 1

            audit_count = (
                (
                    await verify.execute(
                        select(AuditLog.id).where(
                            AuditLog.actor_id.in_(admin_ids),
                            AuditLog.subject_id.in_(admin_ids),
                            AuditLog.action == "admin.role.update",
                        )
                    )
                )
                .scalars()
                .all()
            )
            assert len(audit_count) == 1
    finally:
        async with AsyncSession(engine, expire_on_commit=False) as cleanup:
            await cleanup.execute(
                delete(AuditLog).where(
                    or_(
                        AuditLog.actor_id.in_(admin_ids),
                        AuditLog.subject_id.in_(admin_ids),
                    )
                )
            )
            await cleanup.execute(
                delete(UserRoleHistory).where(
                    or_(
                        UserRoleHistory.user_id.in_(admin_ids),
                        UserRoleHistory.actor_id.in_(admin_ids),
                    )
                )
            )
            await cleanup.execute(delete(UserRole).where(UserRole.user_id.in_(admin_ids)))
            await cleanup.execute(delete(User).where(User.id.in_(admin_ids)))
            await cleanup.commit()
        await engine.dispose()
