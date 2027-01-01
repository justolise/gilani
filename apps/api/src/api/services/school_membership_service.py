from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Literal, cast

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.provisioning import AuthenticatedPrincipal
from api.core.errors import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    request_id_ctx,
)
from api.db.models.audit import AuditLog
from api.db.models.communications import Notification
from api.db.models.identity import (
    School,
    SchoolMembership,
    TeacherProfile,
    User,
    UserProfile,
    UserRole,
)
from api.schemas.school_memberships import (
    AdminSchoolMembershipItem,
    AdminSchoolMembershipListResponse,
    AdminSchoolMembershipReviewRequest,
    StudentSchoolMembershipItem,
    StudentSchoolMembershipListResponse,
    StudentSchoolMembershipRequest,
    TeacherSchoolRosterItem,
    TeacherSchoolRosterResponse,
    VerifiedSchoolItem,
    VerifiedSchoolListResponse,
)

SchoolMembershipStatus = Literal["pending", "active", "rejected", "revoked"]


class SchoolMembershipService:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def _lock_and_verify_admin(self, principal: AuthenticatedPrincipal) -> None:
        """Revalidate administrator authority under the shared role-transition lock."""
        await self._db.execute(select(func.pg_advisory_xact_lock(731204001)))
        result = await self._db.execute(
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
        if result.scalar_one_or_none() is None:
            raise ForbiddenError("Administrator access is no longer active.")

    async def list_verified_schools(
        self,
        search: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> VerifiedSchoolListResponse:
        filters = [School.status == "verified"]
        if search and search.strip():
            filters.append(School.name.ilike(f"%{search.strip()}%"))

        count_result = await self._db.execute(
            select(func.count()).select_from(School).where(*filters)
        )
        total = int(count_result.scalar_one())
        result = await self._db.execute(
            select(School)
            .where(*filters)
            .order_by(func.lower(School.name))
            .limit(min(max(limit, 1), 100))
            .offset(max(offset, 0))
        )
        schools = result.scalars().all()
        return VerifiedSchoolListResponse(
            items=[
                VerifiedSchoolItem(
                    id=school.id,
                    name=school.name,
                    country=school.country,
                    address=school.address,
                )
                for school in schools
            ],
            total=total,
        )

    async def request_student_membership(
        self,
        principal: AuthenticatedPrincipal,
        payload: StudentSchoolMembershipRequest,
    ) -> StudentSchoolMembershipItem:
        if "student" not in principal.roles:
            raise ForbiddenError("Only student accounts can request school membership.")

        school_result = await self._db.execute(
            select(School)
            .where(
                School.id == payload.school_id,
                School.status == "verified",
            )
            .with_for_update()
        )
        school = school_result.scalar_one_or_none()
        if not school:
            raise NotFoundError("Verified school not found.")

        existing_result = await self._db.execute(
            select(SchoolMembership)
            .where(
                SchoolMembership.school_id == school.id,
                SchoolMembership.user_id == principal.user_id,
                SchoolMembership.member_role == "student",
            )
            .with_for_update()
        )
        membership = existing_result.scalar_one_or_none()
        now = datetime.now(UTC)

        if membership:
            if membership.status in {"pending", "active"}:
                raise ConflictError(
                    "You already have a pending or active membership for this school."
                )
            membership.status = "pending"
            membership.reviewed_by = None
            membership.reviewed_at = None
            membership.review_note = None
            membership.updated_at = now
        else:
            membership = SchoolMembership(
                id=uuid.uuid4(),
                school_id=school.id,
                user_id=principal.user_id,
                member_role="student",
                status="pending",
                created_at=now,
                updated_at=now,
            )
            self._db.add(membership)

        self._db.add(
            AuditLog(
                id=uuid.uuid4(),
                actor_id=principal.user_id,
                action="student.school_membership.requested",
                subject_id=membership.id,
                request_id=request_id_ctx.get() or None,
                metadata_={"school_id": str(school.id), "school_name": school.name},
                created_at=now,
            )
        )
        try:
            await self._db.commit()
        except IntegrityError as exc:
            await self._db.rollback()
            raise ConflictError("A school membership request already exists.") from exc

        return StudentSchoolMembershipItem(
            id=membership.id,
            school_id=school.id,
            school_name=school.name,
            country=school.country,
            status=cast(SchoolMembershipStatus, membership.status),
            requested_at=membership.created_at,
            reviewed_at=membership.reviewed_at,
            review_note=membership.review_note,
        )

    async def list_student_memberships(
        self, principal: AuthenticatedPrincipal
    ) -> StudentSchoolMembershipListResponse:
        result = await self._db.execute(
            select(SchoolMembership, School.name, School.country)
            .join(School, School.id == SchoolMembership.school_id)
            .where(
                SchoolMembership.user_id == principal.user_id,
                SchoolMembership.member_role == "student",
            )
            .order_by(SchoolMembership.created_at.desc())
        )
        rows = result.all()
        return StudentSchoolMembershipListResponse(
            items=[
                StudentSchoolMembershipItem(
                    id=membership.id,
                    school_id=membership.school_id,
                    school_name=school_name,
                    country=country,
                    status=cast(SchoolMembershipStatus, membership.status),
                    requested_at=membership.created_at,
                    reviewed_at=membership.reviewed_at,
                    review_note=membership.review_note,
                )
                for membership, school_name, country in rows
            ]
        )

    async def withdraw_student_membership(
        self,
        principal: AuthenticatedPrincipal,
        membership_id: uuid.UUID,
    ) -> StudentSchoolMembershipItem:
        result = await self._db.execute(
            select(SchoolMembership)
            .where(
                SchoolMembership.id == membership_id,
                SchoolMembership.user_id == principal.user_id,
                SchoolMembership.member_role == "student",
                SchoolMembership.status == "pending",
            )
            .with_for_update()
        )
        membership = result.scalar_one_or_none()
        if not membership:
            raise NotFoundError("Pending school membership request not found.")

        school_result = await self._db.execute(
            select(School).where(School.id == membership.school_id)
        )
        school = school_result.scalar_one_or_none()
        if not school:
            raise NotFoundError("School not found.")

        now = datetime.now(UTC)
        membership.status = "revoked"
        membership.updated_at = now
        self._db.add(
            AuditLog(
                id=uuid.uuid4(),
                actor_id=principal.user_id,
                action="student.school_membership.withdrawn",
                subject_id=membership.id,
                request_id=request_id_ctx.get() or None,
                metadata_={"school_id": str(school.id)},
                created_at=now,
            )
        )
        await self._db.commit()
        return StudentSchoolMembershipItem(
            id=membership.id,
            school_id=school.id,
            school_name=school.name,
            country=school.country,
            status=cast(SchoolMembershipStatus, membership.status),
            requested_at=membership.created_at,
            reviewed_at=membership.reviewed_at,
            review_note=membership.review_note,
        )

    async def list_admin_student_memberships(
        self,
        status_filter: str | None = "pending",
        limit: int = 50,
        offset: int = 0,
    ) -> AdminSchoolMembershipListResponse:
        filters = [SchoolMembership.member_role == "student"]
        if status_filter:
            filters.append(SchoolMembership.status == status_filter)

        total = int(
            (
                await self._db.execute(
                    select(func.count()).select_from(SchoolMembership).where(*filters)
                )
            ).scalar_one()
        )
        result = await self._db.execute(
            select(
                SchoolMembership,
                School.name,
                User.id,
                User.email,
                UserProfile.display_name,
                UserProfile.grade_level,
                UserProfile.curriculum,
            )
            .join(School, School.id == SchoolMembership.school_id)
            .join(User, User.id == SchoolMembership.user_id)
            .outerjoin(UserProfile, UserProfile.user_id == User.id)
            .where(*filters)
            .order_by(SchoolMembership.created_at.asc())
            .limit(min(max(limit, 1), 100))
            .offset(max(offset, 0))
        )
        rows = result.all()
        return AdminSchoolMembershipListResponse(
            items=[
                AdminSchoolMembershipItem(
                    id=membership.id,
                    school_id=membership.school_id,
                    school_name=school_name,
                    student_id=user_id,
                    student_email=email,
                    student_display_name=display_name or (email or "").split("@")[0],
                    grade_level=grade_level,
                    curriculum=curriculum,
                    status=cast(SchoolMembershipStatus, membership.status),
                    requested_at=membership.created_at,
                    reviewed_at=membership.reviewed_at,
                    review_note=membership.review_note,
                )
                for (
                    membership,
                    school_name,
                    user_id,
                    email,
                    display_name,
                    grade_level,
                    curriculum,
                ) in rows
            ],
            total=total,
        )

    async def review_student_membership(
        self,
        principal: AuthenticatedPrincipal,
        membership_id: uuid.UUID,
        payload: AdminSchoolMembershipReviewRequest,
    ) -> AdminSchoolMembershipItem:
        await self._lock_and_verify_admin(principal)
        result = await self._db.execute(
            select(SchoolMembership)
            .where(
                SchoolMembership.id == membership_id,
                SchoolMembership.member_role == "student",
            )
            .with_for_update()
        )
        membership = result.scalar_one_or_none()
        if not membership:
            raise NotFoundError("Student school membership request not found.")
        if membership.status != "pending":
            raise ConflictError("Only pending school membership requests can be reviewed.")
        review_note = (payload.review_note or "").strip()
        if payload.status == "rejected" and not review_note:
            raise BadRequestError("A review note is required when rejecting a student membership.")

        school_result = await self._db.execute(
            select(School).where(School.id == membership.school_id).with_for_update()
        )
        school = school_result.scalar_one_or_none()
        if not school:
            raise NotFoundError("School not found.")
        if payload.status == "active" and school.status != "verified":
            raise BadRequestError("Verify the school before approving student membership.")

        student_result = await self._db.execute(
            select(User, UserProfile)
            .outerjoin(UserProfile, UserProfile.user_id == User.id)
            .where(User.id == membership.user_id)
        )
        student_row = student_result.one_or_none()
        if not student_row:
            raise NotFoundError("Student account not found.")
        student, profile = student_row

        role_result = await self._db.execute(
            select(UserRole.role_key).where(
                UserRole.user_id == student.id,
                UserRole.role_key == "student",
                UserRole.revoked_at.is_(None),
            )
        )
        if student.status != "active" or role_result.scalar_one_or_none() is None:
            raise BadRequestError("Only active student accounts can join a school.")

        now = datetime.now(UTC)
        membership.status = payload.status
        membership.reviewed_by = principal.user_id
        membership.reviewed_at = now
        membership.review_note = review_note or None
        membership.updated_at = now

        self._db.add(
            Notification(
                id=uuid.uuid4(),
                user_id=student.id,
                title="School membership updated",
                body=(
                    f"Your request to join {school.name} was approved."
                    if payload.status == "active"
                    else (
                        f"Your request to join {school.name} was not approved. "
                        "Review the note for next steps."
                    )
                ),
                type="school_membership",
                link="/app/school",
                read=False,
                created_at=now,
            )
        )
        self._db.add(
            AuditLog(
                id=uuid.uuid4(),
                actor_id=principal.user_id,
                action="admin.student_school_membership.reviewed",
                subject_id=membership.id,
                request_id=request_id_ctx.get() or None,
                metadata_={
                    "school_id": str(school.id),
                    "student_id": str(student.id),
                    "status": payload.status,
                    "review_note": payload.review_note,
                },
                created_at=now,
            )
        )
        await self._db.commit()
        return AdminSchoolMembershipItem(
            id=membership.id,
            school_id=school.id,
            school_name=school.name,
            student_id=student.id,
            student_email=student.email,
            student_display_name=(
                profile.display_name
                if profile and profile.display_name
                else (student.email or "").split("@")[0]
            ),
            grade_level=profile.grade_level if profile else None,
            curriculum=profile.curriculum if profile else None,
            status=cast(SchoolMembershipStatus, membership.status),
            requested_at=membership.created_at,
            reviewed_at=membership.reviewed_at,
            review_note=membership.review_note,
        )

    async def list_teacher_school_roster(
        self,
        principal: AuthenticatedPrincipal,
        search: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> TeacherSchoolRosterResponse:
        if "teacher" not in principal.roles:
            raise ForbiddenError("Only verified teachers can view a school roster.")

        authority_result = await self._db.execute(
            select(func.identity.is_verified_teacher(principal.user_id))
        )
        if not authority_result.scalar_one():
            raise ForbiddenError(
                "A verified, active teacher affiliation is required to view a school roster."
            )

        profile_result = await self._db.execute(
            select(TeacherProfile).where(
                TeacherProfile.user_id == principal.user_id,
                TeacherProfile.verification_status == "verified",
            )
        )
        teacher_profile = profile_result.scalar_one_or_none()
        if (
            not teacher_profile
            or teacher_profile.application_type != "school"
            or not teacher_profile.school_id
        ):
            raise ForbiddenError(
                "A verified school affiliation is required to view a school roster."
            )

        school_result = await self._db.execute(
            select(School).where(
                School.id == teacher_profile.school_id,
                School.status == "verified",
            )
        )
        school = school_result.scalar_one_or_none()
        if not school:
            raise ForbiddenError("Your school is not currently verified.")

        result = await self._db.execute(
            text(
                "SELECT * FROM identity.list_school_student_roster("
                ":school_id, :search, :limit, :offset)"
            ),
            {
                "school_id": school.id,
                "search": search.strip() if search and search.strip() else None,
                "limit": min(max(limit, 1), 100),
                "offset": max(offset, 0),
            },
        )
        rows = result.mappings().all()
        total = int(rows[0]["total_count"]) if rows else 0
        if not rows and offset > 0:
            # COUNT(*) OVER() cannot return a total when OFFSET removes every row.
            # Probe the first row only so an out-of-range page still reports the
            # correct total and the client can navigate back to a valid page.
            count_probe = await self._db.execute(
                text(
                    "SELECT * FROM identity.list_school_student_roster(:school_id, :search, 1, 0)"
                ),
                {
                    "school_id": school.id,
                    "search": search.strip() if search and search.strip() else None,
                },
            )
            probe_rows = count_probe.mappings().all()
            total = int(probe_rows[0]["total_count"]) if probe_rows else 0

        return TeacherSchoolRosterResponse(
            school_id=school.id,
            school_name=school.name,
            students=[
                TeacherSchoolRosterItem(
                    student_id=row["student_id"],
                    display_name=row["display_name"],
                    grade_level=row["grade_level"],
                    curriculum=row["curriculum"],
                )
                for row in rows
            ],
            total=total,
        )
