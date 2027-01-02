import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from redis.asyncio import Redis
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.guards import AuthenticatedPrincipal, get_current_principal, require_admin
from api.auth.provisioning import invalidate_principal_cache
from api.core.dependencies import get_db, get_redis
from api.core.errors import (
    BadRequestError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
    request_id_ctx,
)
from api.db.models.audit import AuditLog
from api.db.models.commerce import OutboxEvent, Payment, Subscription
from api.db.models.communications import (
    ContactMessage,
    NewsletterSubscriber,
    Notification,
    NotificationLog,
)
from api.db.models.identity import (
    Role,
    SchoolMembership,
    TeacherApplication,
    TeacherProfile,
    TeacherStudentAssignment,
    User,
    UserProfile,
    UserRole,
    UserRoleHistory,
    UserSettings,
)
from api.db.models.knowledge import Note
from api.db.models.learning import (
    Conversation,
    Escalation,
    Message,
    MessageFeedback,
    QuizAttempt,
    StudyPlanItem,
)
from api.db.repositories.commerce_repository import CommerceRepository
from api.schemas.admin import (
    AdminAuditLogItem,
    AdminAuditLogListResponse,
    AdminBroadcastRequest,
    AdminBroadcastResponse,
    AdminContactMessageItem,
    AdminDailyActivityItem,
    AdminEscalationItem,
    AdminFeedbackItem,
    AdminNewsletterSubscriberItem,
    AdminNotificationHealthResponse,
    AdminPaymentItem,
    AdminPlatformReportResponse,
    AdminPlatformStats,
    AdminRateLimitItem,
    AdminUserListResponse,
    AdminUserProfile,
    AdminUserRateLimitsResponse,
    StuckPaymentItem,
    StuckPaymentsResponse,
    UpdateUserPlanRequest,
    UpdateUserPlanResponse,
    UpdateUserRoleRequest,
    UpdateUserRoleResponse,
    UpdateUserStatusRequest,
    UpdateUserStatusResponse,
)
from api.schemas.commerce import AdminPaymentReconcileRequest, AdminPaymentReconcileResponse
from api.services.payment_service import PaymentService
from api.services.rate_limiter_service import RateLimiterService

logger = logging.getLogger(__name__)

_SAFE_AUDIT_METADATA_KEYS = frozenset(
    {
        "previous_role",
        "new_role",
        "reason",
        "plan_key",
        "duration_days",
        "previous_status",
        "new_status",
        "revoked_assignments",
        "revoked_memberships",
        "school_id",
        "membership_id",
        "application_id",
        "provider",
        "status",
        "amount_kes",
        "tokens_per_kes",
        "minimum_amount_kes",
        "price_version",
        "effective_from",
        "source_reference",
        "change_reason",
        "total_tokens",
        "model",
        "finish_reason",
        "continuation_count",
        "response_length",
        "user_id",
        "operation_id",
        "usage_event_count",
        "reservation_status",
        "reserved_credits",
        "included_refunded",
        "purchased_refunded",
        "provider_key",
        "invoice_reference",
        "invoice_id",
        "period_start",
        "period_end",
        "total_reported_cost_usd",
        "line_count",
        "reported_cost_usd",
        "metered_cost_usd",
        "variance_usd",
        "unpriced_usage_event_count",
    }
)

router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(require_admin)],
)


@router.get(
    "/users",
    response_model=AdminUserListResponse,
    status_code=status.HTTP_200_OK,
    summary="List all users with roles and stats (Admin only)",
)
async def list_admin_users(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    search: str | None = Query(default=None, max_length=120),
    role: str | None = Query(default=None, pattern="^(student|teacher|admin)$"),
    db: AsyncSession = Depends(get_db),
) -> Any:
    search_term = search.strip() if search else ""
    search_pattern = f"%{search_term}%" if search_term else None

    # Count and page the same filtered set so the admin search and pagination agree.
    total_stmt = select(func.count(User.id)).outerjoin(UserProfile, UserProfile.user_id == User.id)
    users_stmt = select(User, UserProfile).outerjoin(UserProfile, UserProfile.user_id == User.id)
    if search_pattern:
        search_filter = or_(
            User.email.ilike(search_pattern),
            UserProfile.display_name.ilike(search_pattern),
        )
        total_stmt = total_stmt.where(search_filter)
        users_stmt = users_stmt.where(search_filter)

    if role == "admin":
        admin_ids = select(UserRole.user_id).where(
            UserRole.role_key == "admin",
            UserRole.revoked_at.is_(None),
        )
        total_stmt = total_stmt.where(User.id.in_(admin_ids))
        users_stmt = users_stmt.where(User.id.in_(admin_ids))
    elif role == "teacher":
        teacher_ids = select(UserRole.user_id).where(
            UserRole.role_key == "teacher",
            UserRole.revoked_at.is_(None),
        )
        admin_ids = select(UserRole.user_id).where(
            UserRole.role_key == "admin",
            UserRole.revoked_at.is_(None),
        )
        total_stmt = total_stmt.where(User.id.in_(teacher_ids), ~User.id.in_(admin_ids))
        users_stmt = users_stmt.where(User.id.in_(teacher_ids), ~User.id.in_(admin_ids))
    elif role == "student":
        elevated_ids = select(UserRole.user_id).where(
            UserRole.role_key.in_(("admin", "teacher")),
            UserRole.revoked_at.is_(None),
        )
        total_stmt = total_stmt.where(~User.id.in_(elevated_ids))
        users_stmt = users_stmt.where(~User.id.in_(elevated_ids))

    total_users = (await db.execute(total_stmt)).scalar() or 0
    users_stmt = users_stmt.order_by(User.created_at.desc()).limit(limit).offset(offset)
    results = (await db.execute(users_stmt)).all()

    user_ids = [u.id for u, _ in results]

    # Batch query roles
    roles_map: dict[uuid.UUID, set[str]] = {}
    if user_ids:
        roles_stmt = select(UserRole.user_id, UserRole.role_key).where(
            UserRole.user_id.in_(user_ids),
            UserRole.revoked_at.is_(None),
        )
        for uid, rkey in (await db.execute(roles_stmt)).all():
            roles_map.setdefault(uid, set()).add(rkey)

    # Batch query conversation counts
    convo_counts: dict[uuid.UUID, int] = {}
    if user_ids:
        convo_stmt = (
            select(Conversation.user_id, func.count(Conversation.id))
            .where(Conversation.user_id.in_(user_ids))
            .group_by(Conversation.user_id)
        )
        for uid, count in (await db.execute(convo_stmt)).all():
            convo_counts[uid] = count

    # Batch query active subscription plans
    plans_map: dict[uuid.UUID, str] = {}
    if user_ids:
        now = datetime.now(UTC)
        subs_stmt = select(
            Subscription.user_id, Subscription.plan_key, Subscription.expires_at
        ).where(
            Subscription.user_id.in_(user_ids),
            Subscription.status == "active",
        )
        for uid, pkey, exp in (await db.execute(subs_stmt)).all():
            if exp is None or exp > now:
                plans_map[uid] = pkey

    users_list: list[AdminUserProfile] = []
    for user, profile in results:
        users_list.append(
            AdminUserProfile(
                user_id=user.id,
                display_name=profile.display_name if profile else None,
                email=user.email,
                curriculum=profile.curriculum if profile else None,
                grade_level=profile.grade_level if profile else None,
                role=(
                    "admin"
                    if "admin" in roles_map.get(user.id, {"student"})
                    else "teacher"
                    if "teacher" in roles_map.get(user.id, {"student"})
                    else "student"
                ),
                status=user.status,
                plan_key=plans_map.get(user.id, "free"),
                conversation_count=convo_counts.get(user.id, 0),
                created_at=user.created_at,
            )
        )

    return AdminUserListResponse(users=users_list, total=total_users)


@router.get(
    "/notification-health",
    response_model=AdminNotificationHealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Inspect transactional notification delivery health",
)
async def get_admin_notification_health(
    db: AsyncSession = Depends(get_db),
) -> AdminNotificationHealthResponse:
    now = datetime.now(UTC)
    cutoff = now - timedelta(hours=24)

    pending = (
        await db.scalar(
            select(func.count()).select_from(OutboxEvent).where(OutboxEvent.status == "pending")
        )
        or 0
    )
    due = (
        await db.scalar(
            select(func.count())
            .select_from(OutboxEvent)
            .where(
                OutboxEvent.status == "pending",
                or_(
                    OutboxEvent.next_attempt_at.is_(None),
                    OutboxEvent.next_attempt_at <= now,
                ),
            )
        )
        or 0
    )
    failed = (
        await db.scalar(
            select(func.count()).select_from(OutboxEvent).where(OutboxEvent.status == "failed")
        )
        or 0
    )
    oldest_pending = await db.scalar(
        select(func.min(OutboxEvent.created_at)).where(OutboxEvent.status == "pending")
    )
    processed_24h = (
        await db.scalar(
            select(func.count())
            .select_from(OutboxEvent)
            .where(
                OutboxEvent.status == "processed",
                OutboxEvent.processed_at >= cutoff,
            )
        )
        or 0
    )
    failed_email_24h = (
        await db.scalar(
            select(func.count())
            .select_from(NotificationLog)
            .where(
                NotificationLog.channel == "email",
                NotificationLog.status == "failed",
                NotificationLog.created_at >= cutoff,
            )
        )
        or 0
    )
    last_email_failure = await db.scalar(
        select(func.max(NotificationLog.created_at)).where(
            NotificationLog.channel == "email",
            NotificationLog.status == "failed",
        )
    )

    return AdminNotificationHealthResponse(
        pending_outbox_events=pending,
        due_outbox_events=due,
        failed_outbox_events=failed,
        oldest_pending_at=oldest_pending,
        processed_outbox_events_24h=processed_24h,
        failed_email_deliveries_24h=failed_email_24h,
        last_email_failure_at=last_email_failure,
    )


@router.get(
    "/audit-logs",
    response_model=AdminAuditLogListResponse,
    status_code=status.HTTP_200_OK,
    summary="List security and administrative audit events",
)
async def list_admin_audit_logs(
    action: str | None = Query(default=None, max_length=120),
    actor_id: uuid.UUID | None = None,
    subject_id: uuid.UUID | None = None,
    start_at: datetime | None = None,
    end_at: datetime | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> AdminAuditLogListResponse:
    if start_at and end_at and start_at > end_at:
        raise BadRequestError("start_at must be earlier than or equal to end_at.")

    filters = []
    if action:
        filters.append(AuditLog.action == action)
    if actor_id:
        filters.append(AuditLog.actor_id == actor_id)
    if subject_id:
        filters.append(AuditLog.subject_id == subject_id)
    if start_at:
        filters.append(AuditLog.created_at >= start_at)
    if end_at:
        filters.append(AuditLog.created_at <= end_at)

    total = (
        await db.execute(select(func.count()).select_from(AuditLog).where(*filters))
    ).scalar_one()
    rows = (
        (
            await db.execute(
                select(AuditLog)
                .where(*filters)
                .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
                .limit(limit)
                .offset(offset)
            )
        )
        .scalars()
        .all()
    )

    items = []
    for row in rows:
        raw_metadata = row.metadata_ if isinstance(row.metadata_, dict) else {}
        safe_metadata: dict[str, str | int | float | bool | None] = {}
        for key, value in raw_metadata.items():
            if (
                isinstance(key, str)
                and key in _SAFE_AUDIT_METADATA_KEYS
                and isinstance(value, (str, int, float, bool))
            ):
                safe_metadata[key] = value
        items.append(
            AdminAuditLogItem(
                id=row.id,
                actor_id=row.actor_id,
                action=row.action,
                subject_id=row.subject_id,
                request_id=row.request_id,
                metadata=safe_metadata,
                created_at=row.created_at,
            )
        )
    return AdminAuditLogListResponse(items=items, total=total)


@router.patch(
    "/users/{user_id}/status",
    response_model=UpdateUserStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Suspend or reactivate a user account",
)
async def update_user_status(
    user_id: uuid.UUID,
    payload: UpdateUserStatusRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> UpdateUserStatusResponse:
    if principal.user_id == user_id and payload.status == "suspended":
        raise BadRequestError("You cannot suspend your own administrator account.")

    user = (
        await db.execute(select(User).where(User.id == user_id).with_for_update())
    ).scalar_one_or_none()
    if not user:
        raise NotFoundError("User not found.")

    previous_status = user.status
    now = datetime.now(UTC)
    if previous_status == payload.status:
        return UpdateUserStatusResponse(
            user_id=user_id,
            previous_status=previous_status,
            new_status=payload.status,
            updated_at=now,
        )

    active_roles = set(
        (
            await db.execute(
                select(UserRole.role_key).where(
                    UserRole.user_id == user_id,
                    UserRole.revoked_at.is_(None),
                )
            )
        )
        .scalars()
        .all()
    )
    if payload.status == "suspended" and "admin" in active_roles:
        active_admin_count = (
            await db.execute(
                select(func.count())
                .select_from(UserRole)
                .join(User, User.id == UserRole.user_id)
                .where(
                    UserRole.role_key == "admin",
                    UserRole.revoked_at.is_(None),
                    User.status == "active",
                )
            )
        ).scalar_one()
        if active_admin_count <= 1:
            raise BadRequestError("Cannot suspend the final active administrator.")

    user.status = payload.status
    revoked_assignments = 0
    revoked_memberships = 0

    if payload.status == "suspended":
        # Existing access tokens become invalid immediately. A reactivated user
        # must authenticate again, and previous teaching relationships stay ended.
        user.tokens_valid_after = now

        assignment_filters = []
        if "teacher" in active_roles:
            assignment_filters.append(TeacherStudentAssignment.teacher_id == user_id)
        if "student" in active_roles:
            assignment_filters.append(TeacherStudentAssignment.student_id == user_id)

        if assignment_filters:
            assignment_result = await db.execute(
                select(TeacherStudentAssignment)
                .where(
                    or_(*assignment_filters),
                    TeacherStudentAssignment.status.in_(("pending", "active")),
                )
                .with_for_update()
            )
            affected_assignments = assignment_result.scalars().all()
            revoked_assignments = len(affected_assignments)
            for assignment in affected_assignments:
                assignment.status = "revoked"
                assignment.ended_at = now
                other_user_id = (
                    assignment.student_id
                    if assignment.teacher_id == user_id
                    else assignment.teacher_id
                )
                db.add(
                    Notification(
                        id=uuid.uuid4(),
                        user_id=other_user_id,
                        title=(
                            "Teacher access suspended"
                            if assignment.teacher_id == user_id
                            else "Student account suspended"
                        ),
                        body="A participant's account was suspended by an administrator.",
                        type="teacher_assignment",
                        link="/teacher/learners",
                        read=False,
                        created_at=now,
                    )
                )

        membership_result = await db.execute(
            select(SchoolMembership)
            .where(
                SchoolMembership.user_id == user_id,
                SchoolMembership.status.in_(("pending", "active")),
            )
            .with_for_update()
        )
        memberships = membership_result.scalars().all()
        revoked_memberships = len(memberships)
        for membership in memberships:
            membership.status = "revoked"
            membership.reviewed_by = principal.user_id
            membership.reviewed_at = now
            membership.review_note = payload.reason

    db.add(
        AuditLog(
            id=uuid.uuid4(),
            actor_id=principal.user_id,
            action="admin.user.status_updated",
            subject_id=user_id,
            request_id=request_id_ctx.get() or None,
            metadata_={
                "previous_status": previous_status,
                "new_status": payload.status,
                "reason": payload.reason,
                "revoked_assignments": revoked_assignments,
                "revoked_memberships": revoked_memberships,
            },
            created_at=now,
        )
    )
    await db.commit()
    invalidate_principal_cache(user_id)

    return UpdateUserStatusResponse(
        user_id=user_id,
        previous_status=previous_status,
        new_status=payload.status,
        revoked_assignments=revoked_assignments,
        revoked_memberships=revoked_memberships,
        updated_at=now,
    )


@router.patch(
    "/users/{user_id}/role",
    response_model=UpdateUserRoleResponse,
    status_code=status.HTTP_200_OK,
    summary="Update a user's role with audit trail (Admin only)",
)
async def update_user_role(
    user_id: uuid.UUID,
    payload: UpdateUserRoleRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> UpdateUserRoleResponse:
    # Serialize role transitions before reading or locking target-account rows.
    # Otherwise two concurrent demotions can each lock their own admin row,
    # then wait on the other row while acquiring the global admin lock set.
    await db.execute(select(func.pg_advisory_xact_lock(731204001)))

    # The request principal may have been an admin when the request started but
    # demoted while waiting for the global role-transition lock. Re-check the
    # authoritative role inside this transaction before changing any account.
    actor_admin_role = await db.execute(
        select(UserRole.id)
        .join(User, User.id == UserRole.user_id)
        .where(
            UserRole.user_id == principal.user_id,
            UserRole.role_key == "admin",
            UserRole.revoked_at.is_(None),
            User.status == "active",
            User.email_verified_at.is_not(None),
        )
        .with_for_update(of=UserRole)
    )
    if actor_admin_role.scalar_one_or_none() is None:
        raise ForbiddenError("Administrator access is no longer active.")

    if principal.user_id == user_id and payload.role != "admin":
        raise BadRequestError("Cannot remove your own admin role.")

    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not user:
        raise NotFoundError("User not found.")

    current_roles = (
        (
            await db.execute(
                select(UserRole)
                .where(
                    UserRole.user_id == user_id,
                    UserRole.revoked_at.is_(None),
                )
                .with_for_update()
            )
        )
        .scalars()
        .all()
    )
    active_role_keys = sorted(role.role_key for role in current_roles)
    previous_role = ",".join(active_role_keys) or "student"

    if active_role_keys == [payload.role]:
        return UpdateUserRoleResponse(
            user_id=user_id,
            previous_role=previous_role,
            new_role=payload.role,
            updated_at=datetime.now(UTC),
        )

    if "admin" in active_role_keys and payload.role != "admin":
        if principal.user_id == user_id:
            raise BadRequestError("Cannot remove your own admin role.")
        # Lock every active administrator role row in a stable order before
        # checking the count. Without this shared lock, two concurrent role
        # changes could both observe two admins and remove each other's access.
        active_admin_roles = (
            (
                await db.execute(
                    select(UserRole)
                    .join(User, User.id == UserRole.user_id)
                    .where(
                        UserRole.role_key == "admin",
                        UserRole.revoked_at.is_(None),
                        User.status == "active",
                        User.email_verified_at.is_not(None),
                    )
                    .order_by(UserRole.user_id)
                    .with_for_update(of=UserRole)
                )
            )
            .scalars()
            .all()
        )
        target_is_active_admin = any(role.user_id == user_id for role in active_admin_roles)
        if target_is_active_admin and len(active_admin_roles) <= 1:
            raise BadRequestError("Cannot remove the final active administrator.")

    if payload.role == "teacher":
        verified_profile = (
            await db.execute(
                select(TeacherProfile.user_id).where(
                    TeacherProfile.user_id == user_id,
                    TeacherProfile.verification_status == "verified",
                )
            )
        ).scalar_one_or_none()
        if not verified_profile:
            raise BadRequestError(
                "Teacher access can only be granted after an approved teacher application."
            )

    now = datetime.now(UTC)
    audit_reason = (
        payload.reason.strip()
        if payload.reason and payload.reason.strip()
        else "Administrator role change."
    )
    if "teacher" in active_role_keys and payload.role != "teacher":
        teacher_profile_result = await db.execute(
            select(TeacherProfile).where(TeacherProfile.user_id == user_id).with_for_update()
        )
        teacher_profile = teacher_profile_result.scalar_one_or_none()
        if teacher_profile:
            teacher_profile.verification_status = "suspended"
            teacher_profile.updated_at = now

        assignment_result = await db.execute(
            select(TeacherStudentAssignment)
            .where(
                TeacherStudentAssignment.teacher_id == user_id,
                TeacherStudentAssignment.status.in_(("pending", "active")),
            )
            .with_for_update()
        )
        affected_assignments = assignment_result.scalars().all()
        for assignment in affected_assignments:
            assignment.status = "revoked"
            assignment.ended_at = now
            assignment.updated_at = now
            db.add(
                Notification(
                    id=uuid.uuid4(),
                    user_id=assignment.student_id,
                    title="Teacher access ended",
                    body="Your teacher's access was ended by an administrator.",
                    type="teacher_assignment",
                    link="/app/teachers",
                    read=False,
                    created_at=now,
                )
            )

        membership_result = await db.execute(
            select(SchoolMembership)
            .where(
                SchoolMembership.user_id == user_id,
                SchoolMembership.member_role == "teacher",
                SchoolMembership.status.in_(("pending", "active")),
            )
            .with_for_update()
        )
        for membership in membership_result.scalars().all():
            membership.status = "revoked"
            membership.reviewed_by = principal.user_id
            membership.reviewed_at = now
            membership.updated_at = now
            db.add(
                Notification(
                    id=uuid.uuid4(),
                    user_id=user_id,
                    title="Teacher school affiliation ended",
                    body="Your school affiliation was ended by an administrator.",
                    type="school_membership",
                    link="/app/teacher-application",
                    read=False,
                    created_at=now,
                )
            )

        db.add(
            AuditLog(
                id=uuid.uuid4(),
                actor_id=principal.user_id,
                action="admin.teacher_access.revoked",
                subject_id=user_id,
                request_id=request_id_ctx.get() or None,
                metadata_={
                    "reason": audit_reason,
                    "revoked_assignments": len(affected_assignments),
                },
                created_at=now,
            )
        )

    if "student" in active_role_keys and payload.role != "student":
        student_assignment_result = await db.execute(
            select(TeacherStudentAssignment)
            .where(
                TeacherStudentAssignment.student_id == user_id,
                TeacherStudentAssignment.status.in_(("pending", "active")),
            )
            .with_for_update()
        )
        student_assignments = student_assignment_result.scalars().all()
        for assignment in student_assignments:
            assignment.status = "revoked"
            assignment.ended_at = now
            assignment.updated_at = now
            db.add(
                Notification(
                    id=uuid.uuid4(),
                    user_id=assignment.teacher_id,
                    title="Student relationship ended",
                    body="A student's account role changed and the relationship was ended.",
                    type="teacher_assignment",
                    link="/teacher/learners",
                    read=False,
                    created_at=now,
                )
            )

        student_membership_result = await db.execute(
            select(SchoolMembership)
            .where(
                SchoolMembership.user_id == user_id,
                SchoolMembership.member_role == "student",
                SchoolMembership.status.in_(("pending", "active")),
            )
            .with_for_update()
        )
        for membership in student_membership_result.scalars().all():
            membership.status = "revoked"
            membership.reviewed_by = principal.user_id
            membership.reviewed_at = now
            membership.updated_at = now
            db.add(
                Notification(
                    id=uuid.uuid4(),
                    user_id=user_id,
                    title="School membership ended",
                    body="Your school membership was ended because your account role changed.",
                    type="school_membership",
                    link="/app/school",
                    read=False,
                    created_at=now,
                )
            )

        db.add(
            AuditLog(
                id=uuid.uuid4(),
                actor_id=principal.user_id,
                action="admin.student_access.revoked",
                subject_id=user_id,
                request_id=request_id_ctx.get() or None,
                metadata_={
                    "reason": audit_reason,
                    "revoked_assignments": len(student_assignments),
                },
                created_at=now,
            )
        )

    for role in current_roles:
        # Keep the requested role active when it is already held. This avoids
        # a transient revoke/regrant that could invalidate legitimate scoped
        # teacher access while an administrator is demoted to teacher.
        if role.role_key == payload.role:
            continue
        role.revoked_at = now
        role.updated_at = now

    await db.execute(
        pg_insert(Role)
        .values(key=payload.role, description=f"{payload.role.capitalize()} account")
        .on_conflict_do_nothing(index_elements=[Role.key])
    )
    await db.execute(
        pg_insert(UserRole)
        .values(
            id=uuid.uuid4(),
            user_id=user_id,
            role_key=payload.role,
            revoked_at=None,
            created_at=now,
            updated_at=now,
        )
        .on_conflict_do_update(
            constraint="uq_user_roles_user_role",
            set_={"revoked_at": None, "updated_at": now},
        )
    )

    db.add(
        UserRoleHistory(
            id=uuid.uuid4(),
            user_id=user_id,
            actor_id=principal.user_id,
            previous_role=previous_role,
            new_role=payload.role,
            reason=audit_reason,
            created_at=now,
        )
    )
    db.add(
        AuditLog(
            id=uuid.uuid4(),
            actor_id=principal.user_id,
            action="admin.role.update",
            subject_id=user_id,
            request_id=request_id_ctx.get() or None,
            metadata_={
                "previous_role": previous_role,
                "new_role": payload.role,
                "reason": audit_reason,
            },
            created_at=now,
        )
    )

    await db.commit()
    invalidate_principal_cache(user_id)

    return UpdateUserRoleResponse(
        user_id=user_id,
        previous_role=previous_role,
        new_role=payload.role,
        updated_at=now,
    )


@router.patch(
    "/users/{user_id}/plan",
    response_model=UpdateUserPlanResponse,
    status_code=status.HTTP_200_OK,
    summary="Manually promote or update user subscription plan (Admin only)",
)
async def update_user_plan(
    user_id: uuid.UUID,
    payload: UpdateUserPlanRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> UpdateUserPlanResponse:
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not user:
        raise NotFoundError("User not found.")

    now = datetime.now(UTC)
    active_subs = (
        (
            await db.execute(
                select(Subscription).where(
                    Subscription.user_id == user_id,
                    Subscription.status == "active",
                )
            )
        )
        .scalars()
        .all()
    )

    expires_at: datetime | None = None
    if payload.plan_key == "pro":
        expires_at = now + timedelta(days=payload.duration_days)
        if active_subs:
            active_subs[0].plan_key = "pro"
            active_subs[0].expires_at = expires_at
            for extra in active_subs[1:]:
                extra.status = "cancelled"
        else:
            db.add(
                Subscription(
                    id=uuid.uuid4(),
                    user_id=user_id,
                    plan_key="pro",
                    status="active",
                    expires_at=expires_at,
                    source_payment_id=None,
                )
            )
    else:
        for sub in active_subs:
            sub.status = "cancelled"
            sub.expires_at = now

    db.add(
        AuditLog(
            id=uuid.uuid4(),
            actor_id=principal.user_id,
            action="admin.user.plan_updated",
            subject_id=user_id,
            request_id=None,
            metadata_={
                "plan_key": payload.plan_key,
                "duration_days": payload.duration_days,
            },
            created_at=now,
        )
    )
    await db.commit()

    return UpdateUserPlanResponse(
        user_id=user_id,
        plan_key=payload.plan_key,
        expires_at=expires_at,
        updated_at=now,
    )


@router.get(
    "/escalations",
    response_model=list[AdminEscalationItem],
    status_code=status.HTTP_200_OK,
    summary="List all escalations across all users (Admin only)",
)
async def list_admin_escalations(
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> Any:
    stmt = (
        select(Escalation, UserProfile.display_name)
        .outerjoin(UserProfile, UserProfile.user_id == Escalation.user_id)
        .order_by(Escalation.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    rows = (await db.execute(stmt)).all()

    return [
        AdminEscalationItem(
            id=esc.id,
            conversation_id=esc.conversation_id,
            user_id=esc.user_id,
            user_display_name=display_name,
            reason=esc.reason,
            status=esc.status,
            reviewer_id=esc.reviewer_id,
            created_at=esc.created_at,
        )
        for esc, display_name in rows
    ]


@router.get(
    "/payments",
    response_model=list[AdminPaymentItem],
    status_code=status.HTTP_200_OK,
    summary="List all payment transactions (Admin only)",
)
async def list_admin_payments(
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> Any:
    stmt = (
        select(Payment, UserProfile.display_name)
        .outerjoin(UserProfile, UserProfile.user_id == Payment.user_id)
        .order_by(Payment.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    rows = (await db.execute(stmt)).all()

    return [
        AdminPaymentItem(
            id=pay.id,
            user_id=pay.user_id,
            user_display_name=display_name,
            amount_kes=pay.amount_kes,
            plan_key=pay.plan_key,
            status=pay.status,
            provider_receipt=pay.provider_receipt,
            created_at=pay.created_at,
        )
        for pay, display_name in rows
    ]


@router.post(
    "/payments/{payment_id}/reconcile",
    response_model=AdminPaymentReconcileResponse,
    status_code=status.HTTP_200_OK,
    summary="Safely reconcile an unresolved payment (Admin only)",
)
async def reconcile_admin_payment(
    payment_id: uuid.UUID,
    payload: AdminPaymentReconcileRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> AdminPaymentReconcileResponse:
    service = PaymentService(db)
    return await service.reconcile_payment(
        admin_user_id=principal.user_id,
        payment_id=payment_id,
        action=payload.action,
        reason=payload.reason,
        evidence=payload.evidence,
        checkout_request_id=payload.checkout_request_id,
        provider_receipt=payload.provider_receipt,
    )


@router.get(
    "/rate-limits/{user_id}",
    response_model=AdminUserRateLimitsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get user rate limit usage and quota (Admin only)",
)
async def get_user_rate_limits(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    redis: Redis | None = Depends(get_redis),
) -> Any:
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not user:
        raise NotFoundError("User not found.")

    commerce_repo = CommerceRepository(db)
    sub = await commerce_repo.get_active_subscription(user_id)
    plan_key = sub.plan_key if sub else "free"

    rate_limiter = RateLimiterService(redis=redis)
    usage = await rate_limiter.get_usage_status(user_id, plan_key=plan_key)
    if not usage.get("available", True):
        raise ServiceUnavailableError("Rate limit usage is temporarily unavailable.")

    quotas = []
    for action in ("messages", "quizzes", "planners", "notes"):
        limit_val = int(usage.get(f"daily_{action}_limit", 0))
        rem_val = int(usage.get(f"daily_{action}_remaining", 0))
        quotas.append(
            AdminRateLimitItem(
                action=action,
                limit=limit_val,
                used=max(0, limit_val - rem_val),
                remaining=rem_val,
                resets_in_seconds=int(usage.get("resets_in_seconds", 0)),
            )
        )

    return AdminUserRateLimitsResponse(
        user_id=user_id,
        plan=plan_key,
        quotas=quotas,
    )


@router.post(
    "/rate-limits/{user_id}/reset",
    status_code=status.HTTP_200_OK,
    summary="Reset a user's rate limits (Admin only)",
)
async def reset_user_rate_limits(
    user_id: uuid.UUID,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
    redis: Redis | None = Depends(get_redis),
) -> dict[str, Any]:
    if redis is not None:
        # Delete keys matching user
        keys = [f"rl:{user_id}:{action}" for action in ("messages", "quizzes", "planners", "notes")]
        await redis.delete(*keys)

    audit = AuditLog(
        id=uuid.uuid4(),
        actor_id=principal.user_id,
        action="admin.rate_limit.reset",
        subject_id=user_id,
        request_id=None,
        metadata_={"user_id": str(user_id)},
        created_at=datetime.now(UTC),
    )
    db.add(audit)
    await db.commit()

    return {"message": f"Rate limits reset for user {user_id}", "user_id": str(user_id)}


@router.get(
    "/reports/activity",
    response_model=AdminPlatformReportResponse,
    status_code=status.HTTP_200_OK,
    summary="Get a date-bounded daily platform activity report",
)
async def get_admin_activity_report(
    days: int = Query(default=30, ge=7, le=90),
    db: AsyncSession = Depends(get_db),
) -> AdminPlatformReportResponse:
    today = datetime.now(UTC).date()
    start_date = today - timedelta(days=days - 1)
    start_at = datetime.combine(start_date, datetime.min.time(), tzinfo=UTC)

    daily: dict[str, AdminDailyActivityItem] = {
        (start_date + timedelta(days=offset)).isoformat(): AdminDailyActivityItem(
            date=(start_date + timedelta(days=offset)).isoformat()
        )
        for offset in range(days)
    }

    metric_queries = (
        ("new_users", User.created_at),
        ("conversations", Conversation.created_at),
        ("messages", Message.created_at),
        ("quiz_attempts", QuizAttempt.created_at),
    )
    for metric, timestamp_column in metric_queries:
        rows = (
            await db.execute(
                select(func.date(timestamp_column), func.count())
                .where(timestamp_column >= start_at)
                .group_by(func.date(timestamp_column))
            )
        ).all()
        for day, count in rows:
            key = day.isoformat() if hasattr(day, "isoformat") else str(day)
            if key in daily:
                setattr(daily[key], metric, count)

    completed_rows = (
        await db.execute(
            select(func.date(StudyPlanItem.updated_at), func.count())
            .where(
                StudyPlanItem.completed.is_(True),
                StudyPlanItem.updated_at >= start_at,
            )
            .group_by(func.date(StudyPlanItem.updated_at))
        )
    ).all()
    for day, count in completed_rows:
        key = day.isoformat() if hasattr(day, "isoformat") else str(day)
        if key in daily:
            daily[key].completed_study_items = count

    pending_applications = (
        await db.scalar(
            select(func.count())
            .select_from(TeacherApplication)
            .where(TeacherApplication.status.in_(("pending", "needs_information")))
        )
        or 0
    )
    pending_memberships = (
        await db.scalar(
            select(func.count())
            .select_from(SchoolMembership)
            .where(SchoolMembership.status == "pending")
        )
        or 0
    )

    daily_items = list(daily.values())
    totals = AdminDailyActivityItem(
        date="total",
        new_users=sum(item.new_users for item in daily_items),
        conversations=sum(item.conversations for item in daily_items),
        messages=sum(item.messages for item in daily_items),
        quiz_attempts=sum(item.quiz_attempts for item in daily_items),
        completed_study_items=sum(item.completed_study_items for item in daily_items),
    )
    return AdminPlatformReportResponse(
        period_days=days,
        totals=totals,
        daily=daily_items,
        pending_teacher_applications=pending_applications,
        pending_school_memberships=pending_memberships,
    )


@router.get(
    "/stats",
    response_model=AdminPlatformStats,
    status_code=status.HTTP_200_OK,
    summary="Get overall platform summary statistics (Admin only)",
)
async def get_platform_stats(
    db: AsyncSession = Depends(get_db),
) -> Any:
    total_convos = (await db.execute(select(func.count(Conversation.id)))).scalar() or 0
    total_msgs = (await db.execute(select(func.count(Message.id)))).scalar() or 0
    total_notes = (await db.execute(select(func.count(Note.id)))).scalar() or 0
    total_escs = (await db.execute(select(func.count(Escalation.id)))).scalar() or 0
    open_escs = (
        await db.execute(
            select(func.count(Escalation.id)).where(Escalation.status.in_(["open", "pending"]))
        )
    ).scalar() or 0

    return AdminPlatformStats(
        total_conversations=total_convos,
        total_messages=total_msgs,
        total_notes=total_notes,
        total_escalations=total_escs,
        open_escalations=open_escs,
    )


@router.get(
    "/contact-messages",
    response_model=list[AdminContactMessageItem],
    status_code=status.HTTP_200_OK,
    summary="List contact submissions (Admin only)",
)
async def list_admin_contact_messages(
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> Any:
    stmt = (
        select(ContactMessage)
        .order_by(ContactMessage.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    messages = (await db.execute(stmt)).scalars().all()

    return [
        AdminContactMessageItem(
            id=m.id,
            name=m.name,
            email=m.email,
            message=m.message,
            created_at=m.created_at,
        )
        for m in messages
    ]


@router.get(
    "/newsletter-subscribers",
    response_model=list[AdminNewsletterSubscriberItem],
    status_code=status.HTTP_200_OK,
    summary="List newsletter subscribers (Admin only)",
)
async def list_admin_newsletter_subscribers(
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> Any:
    stmt = (
        select(NewsletterSubscriber)
        .order_by(NewsletterSubscriber.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    subs = (await db.execute(stmt)).scalars().all()

    return [
        AdminNewsletterSubscriberItem(
            id=s.id,
            email=s.email,
            subscribed=s.subscribed,
            created_at=s.created_at,
        )
        for s in subs
    ]


@router.get(
    "/payments/stuck-check",
    response_model=StuckPaymentsResponse,
    status_code=status.HTTP_200_OK,
    summary="Check and report stuck pending payments (Admin or Cron)",
)
async def check_stuck_payments(
    older_than_minutes: int = Query(default=30, ge=5, le=1440),
    db: AsyncSession = Depends(get_db),
) -> StuckPaymentsResponse:
    cutoff = datetime.now(UTC) - timedelta(minutes=older_than_minutes)
    stmt = (
        select(Payment, User, UserProfile)
        .join(User, User.id == Payment.user_id)
        .outerjoin(UserProfile, UserProfile.user_id == User.id)
        .where(
            Payment.status == "pending",
            Payment.created_at <= cutoff,
        )
        .order_by(Payment.created_at.asc())
    )
    results = (await db.execute(stmt)).all()

    stuck_items: list[StuckPaymentItem] = []
    for payment, user, profile in results:
        stuck_items.append(
            StuckPaymentItem(
                id=payment.id,
                user_id=payment.user_id,
                user_display_name=profile.display_name if profile else None,
                user_email=user.email,
                amount_kes=payment.amount_kes,
                plan_key=payment.plan_key,
                checkout_request_id=payment.checkout_request_id,
                created_at=payment.created_at,
            )
        )

    return StuckPaymentsResponse(
        ok=True,
        stuck_count=len(stuck_items),
        payments=stuck_items,
    )


@router.get(
    "/telemetry",
    response_model=dict[str, Any],
    status_code=status.HTTP_200_OK,
    summary="AI usage and latency telemetry summary (Admin only)",
)
async def get_admin_telemetry(
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    stmt = (
        select(AuditLog)
        .where(AuditLog.action == "tutor.message")
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
    )
    rows = list((await db.execute(stmt)).scalars().all())
    total_tokens = 0
    truncated_turns = 0
    model_counts: dict[str, int] = {}
    recent_turns: list[dict[str, Any]] = []
    for row in rows:
        meta = row.metadata_ if isinstance(row.metadata_, dict) else {}
        model_name = str(meta.get("model") or "unknown")
        tokens = int(meta.get("total_tokens") or 0)
        finish_reason = str(meta.get("finish_reason") or "stop")
        continuations = int(meta.get("continuation_count") or 0)
        total_tokens += tokens
        if finish_reason == "max_tokens" or continuations > 0:
            truncated_turns += 1
        model_counts[model_name] = model_counts.get(model_name, 0) + 1
        if len(recent_turns) < 12:
            recent_turns.append(
                {
                    "id": str(row.id),
                    "model": model_name,
                    "total_tokens": tokens,
                    "finish_reason": finish_reason,
                    "continuation_count": continuations,
                    "response_length": int(meta.get("response_length") or 0),
                    "created_at": row.created_at.isoformat() if row.created_at else None,
                }
            )
    return {
        "sampled_turns": len(rows),
        "total_tokens": total_tokens,
        "truncated_turns": truncated_turns,
        "models": model_counts,
        "recent_turns": recent_turns,
    }


@router.get(
    "/feedback",
    response_model=list[AdminFeedbackItem],
    status_code=status.HTTP_200_OK,
    summary="List learner message feedback (Admin only)",
)
async def list_admin_feedback(
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> list[AdminFeedbackItem]:
    stmt = (
        select(MessageFeedback, User, UserProfile)
        .join(User, User.id == MessageFeedback.user_id)
        .outerjoin(UserProfile, UserProfile.user_id == User.id)
        .order_by(MessageFeedback.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    rows = (await db.execute(stmt)).all()
    return [
        AdminFeedbackItem(
            id=fb.id,
            message_id=fb.message_id,
            user_id=fb.user_id,
            user_display_name=profile.display_name if profile else None,
            user_email=user.email,
            rating=fb.rating,
            comment=fb.comment,
            created_at=fb.created_at,
        )
        for fb, user, profile in rows
    ]


@router.post(
    "/notifications/broadcast",
    response_model=AdminBroadcastResponse,
    status_code=status.HTTP_200_OK,
    summary="Send newsletter email and push/in-app broadcasts (Admin only)",
)
async def broadcast_admin_notification(
    payload: AdminBroadcastRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> AdminBroadcastResponse:
    from urllib.parse import urlparse

    from api.core.config import settings
    from api.email.templates import base_email_template, escape_html
    from api.services.email_service import EmailService
    from api.services.push_service import send_web_push_detailed

    # The newsletter list is separate from registered app users and contains
    # only addresses that explicitly opted in through the public signup form.
    newsletter_emails: list[str] = []
    if payload.send_newsletter_email:
        newsletter_stmt = select(NewsletterSubscriber.email).where(
            NewsletterSubscriber.subscribed.is_(True)
        )
        newsletter_emails = list((await db.execute(newsletter_stmt)).scalars().all())

    # App-user preferences control push and in-app delivery. Never infer
    # newsletter consent from an app account or a push subscription.
    settings_rows = (
        await db.execute(
            select(User, UserSettings).join(UserSettings, UserSettings.user_id == User.id)
        )
    ).all()

    recipients: list[tuple[User, dict[str, Any]]] = []
    for user, user_settings in settings_rows:
        prefs = (
            user_settings.custom_preferences
            if isinstance(user_settings.custom_preferences, dict)
            else {}
        )
        subscription = prefs.get("push_subscription")
        has_push = isinstance(subscription, dict) and bool(subscription.get("endpoint"))
        has_digest = bool(prefs.get("notificationsDigest", False))

        if payload.audience == "notifications" and not has_push:
            continue
        if payload.audience == "weekly_digest" and not has_digest:
            continue
        if payload.audience == "all_subscribed" and not (has_push or has_digest):
            continue

        recipients.append((user, subscription if isinstance(subscription, dict) else {}))
        if payload.send_in_app:
            db.add(
                Notification(
                    id=uuid.uuid4(),
                    user_id=user.id,
                    title=payload.title.strip(),
                    body=payload.body.strip(),
                    type="announcement",
                    link=payload.link.strip() if payload.link else None,
                    read=False,
                )
            )

    # Persist inbox notifications before making external network calls.
    if payload.send_in_app:
        await db.flush()
    await db.commit()

    email_svc = EmailService(session=db)
    safe_body = escape_html(payload.body.strip()).replace("\n", "<br/>")
    html_content = base_email_template(
        heading=payload.title.strip(),
        body=f"<p>{safe_body}</p>",
        button_text="Read more →" if payload.link else None,
        button_url=(
            payload.link
            if payload.link and payload.link.startswith(("https://", "http://"))
            else (
                f"{settings.app_url}{payload.link}"
                if payload.link and payload.link.startswith("/")
                else None
            )
        ),
    )

    newsletter_emails_sent = 0
    newsletter_emails_failed = 0
    newsletter_failure_reasons: dict[str, int] = {}
    if payload.send_newsletter_email:
        for email in newsletter_emails:
            try:
                delivered = await email_svc.send_email(
                    to=email,
                    subject=payload.title.strip(),
                    html_content=html_content,
                    plain_text=payload.body.strip(),
                    include_newsletter_unsubscribe=True,
                )
                if delivered:
                    newsletter_emails_sent += 1
                else:
                    newsletter_emails_failed += 1
                    reason = email_svc.last_error_category or "EMAIL_DELIVERY_FAILED"
                    newsletter_failure_reasons[reason] = (
                        newsletter_failure_reasons.get(reason, 0) + 1
                    )
            except Exception:
                logger.exception("Newsletter email delivery failed")
                newsletter_emails_failed += 1
                newsletter_failure_reasons["UNEXPECTED_EMAIL_ERROR"] = (
                    newsletter_failure_reasons.get("UNEXPECTED_EMAIL_ERROR", 0) + 1
                )

    # Retain the legacy option for sending email to the selected app-user
    # audience, independently of the opt-in public newsletter list.
    emails_sent = 0
    if payload.send_email:
        for user, _subscription in recipients:
            if not user.email:
                continue
            try:
                if await email_svc.send_email(
                    to=user.email,
                    subject=payload.title.strip(),
                    html_content=html_content,
                    plain_text=payload.body.strip(),
                    user_id=user.id,
                ):
                    emails_sent += 1
            except Exception:
                logger.exception("Admin notification email delivery failed for user %s", user.id)

    push_sent = 0
    push_failed = 0
    push_failure_reasons: dict[str, int] = {}
    if payload.send_push:
        allowed_hosts = (
            "fcm.googleapis.com",
            "android.googleapis.com",
            "updates.push.services.mozilla.com",
        )
        for user, subscription in recipients:
            # Digest-only recipients are not push targets.
            if not subscription:
                continue
            endpoint = subscription.get("endpoint")
            host = urlparse(endpoint).hostname if isinstance(endpoint, str) else None
            allowed = bool(
                host
                and (
                    host in allowed_hosts
                    or host.endswith(".push.apple.com")
                    or host.endswith(".notify.windows.com")
                )
            )
            delivered = False
            push_error = "PUSH_ENDPOINT_NOT_ALLOWED"
            if allowed:
                delivered, push_error = await send_web_push_detailed(
                    subscription,
                    title=payload.title.strip(),
                    body=payload.body.strip(),
                    url=payload.link,
                )
            if delivered:
                push_sent += 1
                push_error = None
            else:
                push_failed += 1
                reason = push_error or "PUSH_DELIVERY_FAILED"
                push_failure_reasons[reason] = push_failure_reasons.get(reason, 0) + 1

            db.add(
                NotificationLog(
                    id=uuid.uuid4(),
                    user_id=user.id,
                    channel="push",
                    status="sent" if delivered else "failed",
                    error_category=push_error,
                    created_at=datetime.now(UTC),
                )
            )

    now = datetime.now(UTC)
    db.add(
        AuditLog(
            id=uuid.uuid4(),
            actor_id=principal.user_id,
            action="admin.notifications.broadcast",
            subject_id=None,
            request_id=None,
            metadata_={
                "audience": payload.audience,
                "send_newsletter_email": payload.send_newsletter_email,
                "newsletter_recipients": len(newsletter_emails),
                "newsletter_emails_sent": newsletter_emails_sent,
                "newsletter_emails_failed": newsletter_emails_failed,
                "newsletter_failure_reasons": newsletter_failure_reasons,
                "send_push": payload.send_push,
                "push_sent": push_sent,
                "push_failed": push_failed,
                "push_failure_reasons": push_failure_reasons,
                "send_in_app": payload.send_in_app,
                "in_app_created": len(recipients) if payload.send_in_app else 0,
            },
            created_at=now,
        )
    )
    await db.commit()

    return AdminBroadcastResponse(
        ok=True,
        audience=payload.audience,
        recipients_count=len(recipients),
        emails_sent=emails_sent,
        newsletter_emails_sent=newsletter_emails_sent,
        newsletter_emails_failed=newsletter_emails_failed,
        newsletter_failure_reasons=newsletter_failure_reasons,
        push_sent=push_sent,
        push_failed=push_failed,
        push_failure_reasons=push_failure_reasons,
        in_app_created=len(recipients) if payload.send_in_app else 0,
    )
