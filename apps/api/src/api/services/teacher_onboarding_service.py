from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.provisioning import AuthenticatedPrincipal
from api.core.errors import BadRequestError, NotFoundError, request_id_ctx
from api.db.models.audit import AuditLog
from api.db.models.identity import (
    School,
    SchoolMembership,
    TeacherApplication,
    TeacherProfile,
    UserProfile,
)
from api.schemas.teacher import (
    TeacherApplicationCreateRequest,
    TeacherApplicationResponse,
    TeacherApplicationStatusResponse,
    TeacherApplicationUpdateRequest,
    TeacherProfileResponse,
    TeacherSchoolListResponse,
    TeacherSchoolOption,
)


class TeacherOnboardingService:
    def __init__(self, db: AsyncSession):
        self._db = db

    async def get_status(
        self, principal: AuthenticatedPrincipal
    ) -> TeacherApplicationStatusResponse:
        application_result = await self._db.execute(
            select(TeacherApplication, School.name, School.status)
            .outerjoin(School, School.id == TeacherApplication.school_id)
            .where(TeacherApplication.user_id == principal.user_id)
            .order_by(TeacherApplication.submitted_at.desc())
            .limit(1)
        )
        row = application_result.first()
        application_response = None
        if row:
            application, school_name, school_status = row
            application_response = self._application_response(
                application,
                school_name=school_name or application.school_name,
                school_status=school_status,
            )

        profile_result = await self._db.execute(
            select(TeacherProfile).where(TeacherProfile.user_id == principal.user_id)
        )
        teacher_profile = profile_result.scalar_one_or_none()
        profile_response = None
        if teacher_profile:
            profile_response = TeacherProfileResponse(
                application_type=teacher_profile.application_type,
                school_id=teacher_profile.school_id,
                subjects=teacher_profile.subjects or [],
                qualifications=teacher_profile.qualifications or [],
                years_experience=teacher_profile.years_experience,
                professional_bio=teacher_profile.professional_bio,
                verification_status=teacher_profile.verification_status,
                approved_at=teacher_profile.approved_at,
            )

        return TeacherApplicationStatusResponse(
            application=application_response,
            teacher_profile=profile_response,
        )

    async def list_schools(
        self, search: str | None = None, limit: int = 50
    ) -> TeacherSchoolListResponse:
        query = select(School).where(School.status == "verified")
        count_query = select(func.count()).select_from(School).where(School.status == "verified")
        cleaned_search = (search or "").strip()
        if cleaned_search:
            pattern = f"%{cleaned_search}%"
            query = query.where(School.name.ilike(pattern))
            count_query = count_query.where(School.name.ilike(pattern))

        total = int((await self._db.execute(count_query)).scalar_one())
        schools = (
            (
                await self._db.execute(
                    query.order_by(School.name.asc()).limit(min(max(limit, 1), 100))
                )
            )
            .scalars()
            .all()
        )
        return TeacherSchoolListResponse(
            items=[
                TeacherSchoolOption(
                    id=school.id,
                    name=school.name,
                    slug=school.slug,
                    website=school.website,
                )
                for school in schools
            ],
            total=total,
        )

    async def submit_application(
        self,
        principal: AuthenticatedPrincipal,
        payload: TeacherApplicationCreateRequest,
    ) -> TeacherApplicationResponse:
        roles = set(principal.roles)
        if "admin" in roles:
            raise BadRequestError("Administrator accounts cannot submit teacher applications.")
        if "teacher" in roles:
            profile_result = await self._db.execute(
                select(TeacherProfile.verification_status).where(
                    TeacherProfile.user_id == principal.user_id
                )
            )
            teacher_status = profile_result.scalar_one_or_none()
            if teacher_status not in {"verified", "suspended"}:
                raise BadRequestError(
                    "A verified teacher profile is required to change teacher affiliation."
                )
        elif "student" not in roles:
            raise BadRequestError("Complete student onboarding before applying to teach.")

        # Serialize application submissions for this account. The partial unique
        # index remains the final guard if another writer bypasses this service.
        profile_result = await self._db.execute(
            select(UserProfile).where(UserProfile.user_id == principal.user_id).with_for_update()
        )
        profile = profile_result.scalar_one_or_none()
        if not profile or not profile.onboarding_completed:
            raise BadRequestError("Complete your student profile before applying to teach.")

        preferences = dict(profile.preferences or {})
        if preferences.get("age_group") != "18_plus":
            raise BadRequestError(
                "You must confirm that you are 18 or older before applying to teach."
            )

        existing_result = await self._db.execute(
            select(TeacherApplication.id).where(
                TeacherApplication.user_id == principal.user_id,
                TeacherApplication.status.in_(("pending", "needs_information")),
            )
        )
        if existing_result.scalar_one_or_none():
            raise BadRequestError("You already have an open teacher application.")

        school: School | None = None
        membership: SchoolMembership | None = None
        if payload.application_type == "school":
            if payload.school_id:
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
                    raise NotFoundError("The selected verified school could not be found.")
            else:
                school_name = payload.school_name or ""
                existing_school_result = await self._db.execute(
                    select(School)
                    .where(func.lower(School.name) == school_name.lower())
                    .order_by(School.created_at.desc())
                    .limit(1)
                    .with_for_update()
                )
                school = existing_school_result.scalar_one_or_none()
                if school and school.status == "verified":
                    raise BadRequestError(
                        "This school is already verified. Select it from the verified school list."
                    )
                if school and school.status in {"rejected", "suspended"}:
                    raise BadRequestError(
                        "This school is not accepting affiliation requests. Contact support."
                    )
                if not school:
                    slug_base = (
                        re.sub(r"[^a-z0-9]+", "-", school_name.lower()).strip("-")[:150] or "school"
                    )
                    school = School(
                        id=uuid.uuid4(),
                        name=school_name,
                        slug=f"{slug_base}-{uuid.uuid4().hex[:8]}",
                        contact_email=payload.school_contact_email,
                        website=payload.school_website,
                        country="KE",
                        status="pending",
                        created_by=principal.user_id,
                    )
                    self._db.add(school)

            if not school:
                raise NotFoundError("The selected school could not be found.")

            membership_result = await self._db.execute(
                select(SchoolMembership).where(
                    SchoolMembership.school_id == school.id,
                    SchoolMembership.user_id == principal.user_id,
                )
            )
            membership = membership_result.scalar_one_or_none()
            if membership and membership.status in {"rejected", "revoked"}:
                membership.status = "pending"
                membership.reviewed_by = None
                membership.reviewed_at = None
            if not membership:
                membership = SchoolMembership(
                    id=uuid.uuid4(),
                    school_id=school.id,
                    user_id=principal.user_id,
                    member_role="teacher",
                    status="pending",
                )
                self._db.add(membership)

        now = datetime.now(UTC)
        application = TeacherApplication(
            id=uuid.uuid4(),
            user_id=principal.user_id,
            application_type=payload.application_type,
            school_id=school.id if school else None,
            school_name=school.name if school else None,
            school_contact_email=(
                payload.school_contact_email
                if school and not payload.school_id
                else school.contact_email
                if school
                else None
            ),
            school_website=(
                payload.school_website
                if school and not payload.school_id
                else school.website
                if school
                else None
            ),
            subjects=payload.subjects,
            qualifications=payload.qualifications,
            years_experience=payload.years_experience,
            professional_bio=payload.professional_bio,
            status="pending",
            submitted_at=now,
        )
        self._db.add(application)
        self._db.add(
            AuditLog(
                actor_id=principal.user_id,
                action="teacher.application.submitted",
                subject_id=application.id,
                request_id=request_id_ctx.get() or None,
                metadata_={
                    "application_type": payload.application_type,
                    "school_id": str(school.id) if school else None,
                    "subjects": payload.subjects,
                },
                created_at=now,
            )
        )

        try:
            await self._db.commit()
        except IntegrityError as exc:
            await self._db.rollback()
            raise BadRequestError(
                "An open teacher application or school membership already exists."
            ) from exc

        return self._application_response(
            application,
            school_name=school.name if school else None,
            school_status=school.status if school else None,
        )

    async def update_application(
        self,
        principal: AuthenticatedPrincipal,
        application_id: uuid.UUID,
        payload: TeacherApplicationUpdateRequest,
    ) -> TeacherApplicationResponse:
        result = await self._db.execute(
            select(TeacherApplication)
            .where(
                TeacherApplication.id == application_id,
                TeacherApplication.user_id == principal.user_id,
            )
            .with_for_update()
        )
        application = result.scalar_one_or_none()
        if not application:
            raise NotFoundError("Teacher application not found.")
        if application.status not in {"pending", "needs_information"}:
            raise BadRequestError("Only an open teacher application can be updated.")

        application.subjects = payload.subjects
        application.qualifications = payload.qualifications
        application.years_experience = payload.years_experience
        application.professional_bio = payload.professional_bio
        if application.status == "needs_information":
            application.status = "pending"
            application.review_note = None
            application.reviewed_by = None
            application.reviewed_at = None
        self._db.add(
            AuditLog(
                actor_id=principal.user_id,
                action="teacher.application.updated",
                subject_id=application.id,
                request_id=request_id_ctx.get() or None,
                metadata_={"application_type": application.application_type},
                created_at=datetime.now(UTC),
            )
        )
        await self._db.commit()
        return self._application_response(application)

    async def withdraw_application(
        self,
        principal: AuthenticatedPrincipal,
        application_id: uuid.UUID,
    ) -> TeacherApplicationResponse:
        result = await self._db.execute(
            select(TeacherApplication)
            .where(
                TeacherApplication.id == application_id,
                TeacherApplication.user_id == principal.user_id,
            )
            .with_for_update()
        )
        application = result.scalar_one_or_none()
        if not application:
            raise NotFoundError("Teacher application not found.")
        if application.status not in {"pending", "needs_information"}:
            raise BadRequestError("Only an open teacher application can be withdrawn.")

        now = datetime.now(UTC)
        application.status = "withdrawn"
        membership_result = (
            await self._db.execute(
                select(SchoolMembership).where(
                    SchoolMembership.user_id == principal.user_id,
                    SchoolMembership.school_id == application.school_id,
                    SchoolMembership.member_role == "teacher",
                    SchoolMembership.status == "pending",
                )
            )
            if application.school_id
            else None
        )
        if membership_result:
            membership = membership_result.scalar_one_or_none()
            if membership:
                membership.status = "revoked"
                membership.reviewed_by = None
                membership.reviewed_at = None
        self._db.add(
            AuditLog(
                actor_id=principal.user_id,
                action="teacher.application.withdrawn",
                subject_id=application.id,
                request_id=request_id_ctx.get() or None,
                metadata_={"application_type": application.application_type},
                created_at=now,
            )
        )
        await self._db.commit()
        return self._application_response(application)

    @staticmethod
    def _application_response(
        application: TeacherApplication,
        school_name: str | None = None,
        school_status: str | None = None,
    ) -> TeacherApplicationResponse:
        return TeacherApplicationResponse(
            id=application.id,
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
