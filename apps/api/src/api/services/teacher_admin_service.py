from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.provisioning import AuthenticatedPrincipal, invalidate_principal_cache
from api.core.errors import BadRequestError, ForbiddenError, NotFoundError, request_id_ctx
from api.db.models.audit import AuditLog
from api.db.models.communications import Notification
from api.db.models.identity import (
    Role,
    School,
    SchoolMembership,
    TeacherApplication,
    TeacherProfile,
    TeacherStudentAssignment,
    User,
    UserProfile,
    UserRole,
    UserRoleHistory,
)
from api.schemas.admin_teachers import (
    AdminSchoolCreateRequest,
    AdminSchoolItem,
    AdminSchoolListResponse,
    AdminSchoolReviewRequest,
    AdminTeacherApplicationItem,
    AdminTeacherApplicationListResponse,
    AdminTeacherApplicationReviewRequest,
)


class TeacherAdminService:
    def __init__(self, db: AsyncSession):
        self._db = db

    async def _lock_and_verify_admin(self, principal: AuthenticatedPrincipal) -> None:
        """Serialize sensitive admin changes and re-check the actor after waiting."""
        await self._db.execute(select(func.pg_advisory_xact_lock(731204001)))
        actor_admin_role = await self._db.execute(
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

    async def list_applications(
        self, status_filter: str | None = "pending", limit: int = 50, offset: int = 0
    ) -> AdminTeacherApplicationListResponse:
        filters = []
        if status_filter:
            filters.append(TeacherApplication.status == status_filter)
        count_query = select(func.count()).select_from(TeacherApplication)
        query = (
            select(
                TeacherApplication,
                User.email,
                UserProfile.display_name,
                School.name,
                School.status,
            )
            .join(User, User.id == TeacherApplication.user_id)
            .outerjoin(UserProfile, UserProfile.user_id == TeacherApplication.user_id)
            .outerjoin(School, School.id == TeacherApplication.school_id)
            .order_by(TeacherApplication.submitted_at.desc())
            .limit(min(max(limit, 1), 100))
            .offset(max(offset, 0))
        )
        if filters:
            query = query.where(*filters)
            count_query = count_query.where(*filters)

        total = (await self._db.execute(count_query)).scalar_one()
        rows = (await self._db.execute(query)).all()
        return AdminTeacherApplicationListResponse(
            items=[
                AdminTeacherApplicationItem(
                    id=application.id,
                    user_id=application.user_id,
                    user_email=email,
                    user_display_name=display_name,
                    application_type=application.application_type,
                    school_id=application.school_id,
                    school_name=school_name or application.school_name,
                    school_status=school_status,
                    subjects=application.subjects or [],
                    qualifications=application.qualifications or [],
                    years_experience=application.years_experience,
                    professional_bio=application.professional_bio,
                    status=application.status,
                    submitted_at=application.submitted_at,
                    reviewed_at=application.reviewed_at,
                    review_note=application.review_note,
                )
                for application, email, display_name, school_name, school_status in rows
            ],
            total=total,
        )

    async def list_schools(
        self, status_filter: str | None = "pending", limit: int = 50, offset: int = 0
    ) -> AdminSchoolListResponse:
        query = select(School).order_by(School.created_at.desc())
        count_query = select(func.count()).select_from(School)
        if status_filter:
            query = query.where(School.status == status_filter)
            count_query = count_query.where(School.status == status_filter)

        total = (await self._db.execute(count_query)).scalar_one()
        schools = (
            (await self._db.execute(query.limit(min(max(limit, 1), 100)).offset(max(offset, 0))))
            .scalars()
            .all()
        )
        return AdminSchoolListResponse(
            items=[
                AdminSchoolItem(
                    id=school.id,
                    name=school.name,
                    slug=school.slug,
                    contact_email=school.contact_email,
                    website=school.website,
                    address=school.address,
                    country=school.country,
                    status=school.status,
                    created_by=school.created_by,
                    reviewed_at=school.reviewed_at,
                    review_note=school.review_note,
                )
                for school in schools
            ],
            total=total,
        )

    async def create_school(
        self,
        principal: AuthenticatedPrincipal,
        payload: AdminSchoolCreateRequest,
    ) -> AdminSchoolItem:
        await self._lock_and_verify_admin(principal)
        base_slug = re.sub(r"[^a-z0-9]+", "-", payload.name.lower()).strip("-") or "school"
        slug = f"{base_slug[:60]}-{uuid.uuid4().hex[:6]}"
        now = datetime.now(UTC)
        school = School(
            id=uuid.uuid4(),
            name=payload.name,
            slug=slug,
            contact_email=payload.contact_email,
            website=payload.website,
            address=payload.address,
            country=payload.country,
            status=payload.status,
            created_by=principal.user_id,
            reviewed_by=principal.user_id if payload.status == "verified" else None,
            reviewed_at=now if payload.status == "verified" else None,
            review_note="Created by administrator" if payload.status == "verified" else None,
        )
        self._db.add(school)
        self._db.add(
            AuditLog(
                id=uuid.uuid4(),
                actor_id=principal.user_id,
                action="admin.school.created",
                subject_id=school.id,
                request_id=request_id_ctx.get() or None,
                metadata_={"name": school.name, "slug": school.slug, "status": school.status},
                created_at=now,
            )
        )
        await self._db.commit()
        await self._db.refresh(school)
        return AdminSchoolItem(
            id=school.id,
            name=school.name,
            slug=school.slug,
            contact_email=school.contact_email,
            website=school.website,
            address=school.address,
            country=school.country,
            status=school.status,
            created_by=school.created_by,
            reviewed_at=school.reviewed_at,
            review_note=school.review_note,
        )

    async def review_application(
        self,
        principal: AuthenticatedPrincipal,
        application_id: uuid.UUID,
        payload: AdminTeacherApplicationReviewRequest,
    ) -> AdminTeacherApplicationItem:
        if (
            payload.status in {"rejected", "needs_information"}
            and not (payload.review_note or "").strip()
        ):
            raise BadRequestError(
                "A review note is required when rejecting an application or requesting information."
            )

        # Verify current authority after acquiring the shared role-transition lock.
        await self._lock_and_verify_admin(principal)
        result = await self._db.execute(
            select(TeacherApplication)
            .where(TeacherApplication.id == application_id)
            .with_for_update()
        )
        application = result.scalar_one_or_none()
        if not application:
            raise NotFoundError("Teacher application not found.")
        if application.status not in {"pending", "needs_information"}:
            raise BadRequestError("This teacher application has already been closed.")

        now = datetime.now(UTC)
        review_note = (payload.review_note or "").strip() or None
        school: School | None = None
        if application.application_type == "school":
            school_result = await self._db.execute(
                select(School).where(School.id == application.school_id).with_for_update()
            )
            school = school_result.scalar_one_or_none()
            if payload.status == "approved" and (not school or school.status != "verified"):
                raise BadRequestError(
                    "Verify the school before approving this teacher application."
                )

        application.status = payload.status
        application.reviewed_by = principal.user_id
        application.reviewed_at = now
        application.review_note = review_note

        if payload.status == "approved":
            profile_result = await self._db.execute(
                select(TeacherProfile)
                .where(TeacherProfile.user_id == application.user_id)
                .with_for_update()
            )
            teacher_profile = profile_result.scalar_one_or_none()
            if teacher_profile:
                teacher_profile.application_type = application.application_type
                teacher_profile.school_id = application.school_id
                teacher_profile.subjects = application.subjects
                teacher_profile.qualifications = application.qualifications
                teacher_profile.years_experience = application.years_experience
                teacher_profile.professional_bio = application.professional_bio
                teacher_profile.verification_status = "verified"
                teacher_profile.approved_at = now
            else:
                self._db.add(
                    TeacherProfile(
                        user_id=application.user_id,
                        application_type=application.application_type,
                        school_id=application.school_id,
                        subjects=application.subjects,
                        qualifications=application.qualifications,
                        years_experience=application.years_experience,
                        professional_bio=application.professional_bio,
                        verification_status="verified",
                        approved_at=now,
                    )
                )

            existing_memberships = (
                (
                    await self._db.execute(
                        select(SchoolMembership)
                        .where(
                            SchoolMembership.user_id == application.user_id,
                            SchoolMembership.member_role == "teacher",
                            SchoolMembership.status == "active",
                        )
                        .with_for_update()
                    )
                )
                .scalars()
                .all()
            )
            for existing_membership in existing_memberships:
                if (
                    application.application_type != "school"
                    or existing_membership.school_id != application.school_id
                ):
                    existing_membership.status = "revoked"
                    existing_membership.reviewed_by = principal.user_id
                    existing_membership.reviewed_at = now

            active_assignments = (
                (
                    await self._db.execute(
                        select(TeacherStudentAssignment)
                        .where(
                            TeacherStudentAssignment.teacher_id == application.user_id,
                            TeacherStudentAssignment.status.in_(("pending", "active")),
                        )
                        .with_for_update()
                    )
                )
                .scalars()
                .all()
            )
            target_assignment_school_id = (
                application.school_id if application.application_type == "school" else None
            )
            for assignment in active_assignments:
                if assignment.school_id != target_assignment_school_id:
                    assignment.status = "revoked"
                    assignment.ended_at = now
                    assignment.updated_at = now
                    self._db.add(
                        Notification(
                            id=uuid.uuid4(),
                            user_id=assignment.student_id,
                            title="Teacher relationship ended",
                            body=(
                                "Your teacher's verified affiliation changed, so this "
                                "learning relationship has ended. You can review new "
                                "teacher requests in your account."
                            ),
                            type="teacher_assignment",
                            link="/app/teachers",
                            read=False,
                            created_at=now,
                        )
                    )

            if application.application_type == "school" and school:
                membership_result = await self._db.execute(
                    select(SchoolMembership)
                    .where(
                        SchoolMembership.school_id == school.id,
                        SchoolMembership.user_id == application.user_id,
                    )
                    .with_for_update()
                )
                membership = membership_result.scalar_one_or_none()
                if membership:
                    membership.status = "active"
                    membership.member_role = "teacher"
                    membership.reviewed_by = principal.user_id
                    membership.reviewed_at = now
                else:
                    self._db.add(
                        SchoolMembership(
                            id=uuid.uuid4(),
                            school_id=school.id,
                            user_id=application.user_id,
                            member_role="teacher",
                            status="active",
                            reviewed_by=principal.user_id,
                            reviewed_at=now,
                        )
                    )

            active_roles_result = await self._db.execute(
                select(UserRole)
                .where(
                    UserRole.user_id == application.user_id,
                    UserRole.revoked_at.is_(None),
                )
                .with_for_update()
            )
            active_role_rows = active_roles_result.scalars().all()
            active_roles = sorted(role.role_key for role in active_role_rows)
            teacher_role_active = "teacher" in active_roles
            # Teacher approval replaces the default student role, but it must
            # never revoke a separate administrator grant.
            for role in active_role_rows:
                if role.role_key == "student":
                    role.revoked_at = now
                    role.updated_at = now

            await self._db.execute(
                pg_insert(Role)
                .values(
                    key="teacher",
                    description="Verified teacher with assigned learner access.",
                )
                .on_conflict_do_nothing(index_elements=[Role.key])
            )
            if not teacher_role_active:
                await self._db.execute(
                    pg_insert(UserRole)
                    .values(
                        id=uuid.uuid4(),
                        user_id=application.user_id,
                        role_key="teacher",
                        revoked_at=None,
                        created_at=now,
                        updated_at=now,
                    )
                    .on_conflict_do_update(
                        constraint="uq_user_roles_user_role",
                        set_={"revoked_at": None, "updated_at": now},
                    )
                )

            new_roles = sorted((set(active_roles) - {"student"}) | {"teacher"})
            if new_roles != active_roles:
                self._db.add(
                    UserRoleHistory(
                        id=uuid.uuid4(),
                        user_id=application.user_id,
                        actor_id=principal.user_id,
                        previous_role=",".join(active_roles) or None,
                        new_role=",".join(new_roles),
                        reason=review_note or "Teacher application approved by an administrator.",
                        created_at=now,
                    )
                )
            invalidate_principal_cache(application.user_id)

        elif payload.status == "rejected" and application.school_id:
            membership_result = await self._db.execute(
                select(SchoolMembership)
                .where(
                    SchoolMembership.school_id == application.school_id,
                    SchoolMembership.user_id == application.user_id,
                    SchoolMembership.status == "pending",
                )
                .with_for_update()
            )
            membership = membership_result.scalar_one_or_none()
            if membership:
                membership.status = "rejected"
                membership.reviewed_by = principal.user_id
                membership.reviewed_at = now

        self._db.add(
            AuditLog(
                actor_id=principal.user_id,
                action="admin.teacher_application.reviewed",
                subject_id=application.id,
                request_id=request_id_ctx.get() or None,
                metadata_={
                    "user_id": str(application.user_id),
                    "application_type": application.application_type,
                    "decision": payload.status,
                    "school_id": str(application.school_id) if application.school_id else None,
                    "review_note": review_note,
                },
                created_at=now,
            )
        )
        await self._db.commit()
        return await self._get_application_item(application.id)

    async def review_school(
        self,
        principal: AuthenticatedPrincipal,
        school_id: uuid.UUID,
        payload: AdminSchoolReviewRequest,
    ) -> AdminSchoolItem:
        await self._lock_and_verify_admin(principal)
        if payload.status in {"rejected", "suspended"} and not (payload.review_note or "").strip():
            raise BadRequestError(
                "A review note is required when rejecting or suspending a school."
            )

        result = await self._db.execute(
            select(School).where(School.id == school_id).with_for_update()
        )
        school = result.scalar_one_or_none()
        if not school:
            raise NotFoundError("School not found.")
        if school.status == "verified" and payload.status == "verified":
            raise BadRequestError("This school is already verified.")

        now = datetime.now(UTC)
        review_note = (payload.review_note or "").strip() or None
        school.status = payload.status
        school.reviewed_by = principal.user_id
        school.reviewed_at = now
        school.review_note = review_note

        if payload.status in {"rejected", "suspended"}:
            teacher_profiles = (
                (
                    await self._db.execute(
                        select(TeacherProfile)
                        .where(TeacherProfile.school_id == school.id)
                        .with_for_update()
                    )
                )
                .scalars()
                .all()
            )
            for teacher_profile in teacher_profiles:
                teacher_profile.verification_status = "suspended"
                teacher_profile.updated_at = now
                self._db.add(
                    Notification(
                        id=uuid.uuid4(),
                        user_id=teacher_profile.user_id,
                        title="School affiliation suspended",
                        body=(
                            f"Your teacher affiliation with {school.name} was {school.status}. "
                            "You may submit a new application using another school or as an "
                            "independent teacher."
                        ),
                        type="school_membership",
                        link="/teacher/affiliation",
                        read=False,
                        created_at=now,
                    )
                )

            affected_applications = (
                (
                    await self._db.execute(
                        select(TeacherApplication)
                        .where(
                            TeacherApplication.school_id == school.id,
                            TeacherApplication.status.in_(
                                ("pending", "needs_information", "approved")
                            ),
                        )
                        .with_for_update()
                    )
                )
                .scalars()
                .all()
            )
            for application in affected_applications:
                application.status = "rejected"
                application.reviewed_by = principal.user_id
                application.reviewed_at = now
                application.review_note = (
                    f"The school affiliation was {school.status}. "
                    "You may submit a new application using another school "
                    "or as an independent teacher."
                )

            membership_result = await self._db.execute(
                select(SchoolMembership)
                .where(
                    SchoolMembership.school_id == school.id,
                    SchoolMembership.member_role.in_(("teacher", "student", "school_admin")),
                    SchoolMembership.status.in_(("pending", "active")),
                )
                .with_for_update()
            )
            notified_student_ids: set[uuid.UUID] = set()
            for membership in membership_result.scalars().all():
                previous_status = membership.status
                membership.status = "rejected" if previous_status == "pending" else "revoked"
                membership.reviewed_by = principal.user_id
                membership.reviewed_at = now
                membership.review_note = f"School {school.status} by an administrator."
                membership.updated_at = now
                if membership.member_role in {"student", "school_admin"}:
                    notified_student_ids.add(membership.user_id)
                    self._db.add(
                        Notification(
                            id=uuid.uuid4(),
                            user_id=membership.user_id,
                            title="School membership updated",
                            body=(
                                f"Your request to join {school.name} was not approved because "
                                f"the school was {school.status}."
                                if previous_status == "pending"
                                else (
                                    f"Your membership at {school.name} ended because the school "
                                    f"was {school.status}. School-based teacher access has also "
                                    "ended."
                                )
                            ),
                            type="school_membership",
                            link="/app/school",
                            read=False,
                            created_at=now,
                        )
                    )

            assignment_result = await self._db.execute(
                select(TeacherStudentAssignment)
                .where(
                    TeacherStudentAssignment.school_id == school.id,
                    TeacherStudentAssignment.status.in_(("pending", "active")),
                )
                .with_for_update()
            )
            for assignment in assignment_result.scalars().all():
                assignment.status = "revoked"
                assignment.ended_at = now
                assignment.updated_at = now
                if assignment.student_id not in notified_student_ids:
                    self._db.add(
                        Notification(
                            id=uuid.uuid4(),
                            user_id=assignment.student_id,
                            title="Teacher access ended",
                            body=(
                                "Your teacher's school affiliation was suspended, "
                                "so this learning relationship has ended."
                            ),
                            type="teacher_assignment",
                            link="/app/teachers",
                            read=False,
                            created_at=now,
                        )
                    )

        self._db.add(
            AuditLog(
                actor_id=principal.user_id,
                action="admin.school.reviewed",
                subject_id=school.id,
                request_id=request_id_ctx.get() or None,
                metadata_={
                    "decision": payload.status,
                    "school_name": school.name,
                    "review_note": review_note,
                },
                created_at=now,
            )
        )
        await self._db.commit()
        return AdminSchoolItem(
            id=school.id,
            name=school.name,
            slug=school.slug,
            contact_email=school.contact_email,
            website=school.website,
            address=school.address,
            country=school.country,
            status=school.status,
            created_by=school.created_by,
            reviewed_at=school.reviewed_at,
            review_note=school.review_note,
        )

    async def _get_application_item(self, application_id: uuid.UUID) -> AdminTeacherApplicationItem:
        result = await self._db.execute(
            select(
                TeacherApplication,
                User.email,
                UserProfile.display_name,
                School.name,
                School.status,
            )
            .join(User, User.id == TeacherApplication.user_id)
            .outerjoin(UserProfile, UserProfile.user_id == TeacherApplication.user_id)
            .outerjoin(School, School.id == TeacherApplication.school_id)
            .where(TeacherApplication.id == application_id)
        )
        row = result.one()
        application, email, display_name, school_name, school_status = row
        return AdminTeacherApplicationItem(
            id=application.id,
            user_id=application.user_id,
            user_email=email,
            user_display_name=display_name,
            application_type=application.application_type,
            school_id=application.school_id,
            school_name=school_name or application.school_name,
            school_status=school_status,
            subjects=application.subjects or [],
            qualifications=application.qualifications or [],
            years_experience=application.years_experience,
            professional_bio=application.professional_bio,
            status=application.status,
            submitted_at=application.submitted_at,
            reviewed_at=application.reviewed_at,
            review_note=application.review_note,
        )
