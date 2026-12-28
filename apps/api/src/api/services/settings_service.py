"""
Settings Domain Service.

Owns all settings reads, updates, role filtering, audit logging,
history clearance, data export, and OTP-confirmed account deletion.
All settings are stored permanently in the identity.user_settings DB table.
"""

from __future__ import annotations

import hashlib
import logging
import secrets
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.provisioning import AuthenticatedPrincipal, invalidate_principal_cache
from api.core.cache import CacheService
from api.core.config import settings
from api.core.errors import (
    BadRequestError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
    request_id_ctx,
)
from api.db.models.audit import AuditLog
from api.db.models.commerce import (
    OutboxEvent,
    Payment,
    Subscription,
    WalletAccount,
    WalletLedgerEntry,
)
from api.db.models.communications import (
    NewsletterSubscriber,
    Notification,
    NotificationLog,
)
from api.db.models.identity import (
    GuardianConsent,
    SchoolMembership,
    TeacherApplication,
    TeacherProfile,
    TeacherStudentAssignment,
    UserIdentity,
    UserProfile,
    UserRole,
    UserRoleHistory,
    UserSettings,
)
from api.db.models.knowledge import Note, NoteChunk
from api.db.models.learning import (
    Conversation,
    Escalation,
    Message,
    MessageFeedback,
    Quiz,
    QuizAttempt,
    RevisionSchedule,
    StudyPlan,
    StudyPlanItem,
)
from api.db.repositories.identity_repository import IdentityRepository
from api.db.session import set_rls_user_context
from api.schemas.settings import (
    AccountDeletionResponse,
    AccountExportResponse,
    AdminRoleSettings,
    ConsentSettings,
    LocaleSettings,
    PedagogicalSettings,
    SettingsResponse,
    SettingsUpdateRequest,
    TeacherRoleSettings,
)
from api.services.email_service import EmailService

logger = logging.getLogger(__name__)

# Account deletion OTP TTL: 10 minutes
DELETION_OTP_TTL_SECONDS = 600
# In-memory OTP storage is retained only for local/test environments.
_IN_MEMORY_DELETION_OTPS: dict[uuid.UUID, tuple[str, float, int]] = {}
MAX_DELETION_OTP_ATTEMPTS = 5


class SettingsService:
    """Manages role-aware settings, preferences, and account management."""

    def __init__(
        self,
        session: AsyncSession,
        cache: CacheService | None = None,
        email_service: EmailService | None = None,
    ) -> None:
        self._s = session
        self._identity_repo = IdentityRepository(session)
        self._cache = cache
        self._email_service = email_service or EmailService(session)

    async def get_settings(self, principal: AuthenticatedPrincipal) -> SettingsResponse:
        """Fetch role-aware settings tailored to user's permissions from user_settings table."""
        user = await self._identity_repo.get_user_by_id(principal.user_id)
        if user is None:
            raise NotFoundError("User account not found.")

        profile = await self._identity_repo.get_profile(principal.user_id)
        user_settings = await self._identity_repo.get_or_create_settings(principal.user_id)

        locale = LocaleSettings(
            language=user_settings.language or "en",
            date_format=user_settings.date_format or "YYYY-MM-DD",
            time_zone=user_settings.time_zone or "Africa/Nairobi",
        )

        pedagogy = PedagogicalSettings(
            tutor_tone=user_settings.tutor_tone or "encouraging",
            tutor_style=user_settings.tutor_style or "socratic",
            tutor_depth=user_settings.tutor_depth or "standard",
            latex_auto_render=True
            if user_settings.latex_auto_render is None
            else user_settings.latex_auto_render,
            code_execution_enabled=True
            if user_settings.code_execution_enabled is None
            else user_settings.code_execution_enabled,
        )

        consent = ConsentSettings(
            # pyrefly: ignore[unnecessary-type-conversion]
            disclaimer_accepted=bool(user_settings.disclaimer_accepted),
            # pyrefly: ignore[unnecessary-type-conversion]
            cookie_consent=bool(user_settings.cookie_consent),
            cookie_categories=list(user_settings.cookie_categories)
            if isinstance(user_settings.cookie_categories, list)
            else ["necessary"],
            # pyrefly: ignore[unnecessary-type-conversion]
            analytics_consent=bool(user_settings.analytics_consent),
        )

        roles = set(principal.roles)

        # Role-aware conditional settings
        teacher_settings: TeacherRoleSettings | None = None
        if "teacher" in roles or "admin" in roles:
            teacher_settings = TeacherRoleSettings.model_validate(
                user_settings.teacher_settings
                if isinstance(user_settings.teacher_settings, dict)
                else {}
            )

        admin_settings: AdminRoleSettings | None = None
        if "admin" in roles:
            admin_settings = AdminRoleSettings.model_validate(
                user_settings.admin_settings
                if isinstance(user_settings.admin_settings, dict)
                else {}
            )

        return SettingsResponse(
            user_id=user.id,
            email=user.email,
            roles=list(principal.roles),
            display_name=profile.display_name if profile else None,
            avatar_url=user_settings.avatar_url,
            curriculum=profile.curriculum if profile else None,
            grade_level=profile.grade_level if profile else None,
            onboarding_completed=profile.onboarding_completed if profile else False,
            locale=locale,
            pedagogy=pedagogy,
            consent=consent,
            custom_preferences=dict(user_settings.custom_preferences)
            if isinstance(user_settings.custom_preferences, dict)
            else {},
            teacher_settings=teacher_settings,
            admin_settings=admin_settings,
            updated_at=user_settings.updated_at
            or (profile.updated_at if profile else user.created_at),
        )

    async def update_settings(
        self,
        principal: AuthenticatedPrincipal,
        payload: SettingsUpdateRequest,
    ) -> SettingsResponse:
        """Update settings with strict role-based access validation and DB persistence."""
        roles = set(principal.roles)

        # Strict RBAC enforcement
        if payload.teacher_settings is not None and not ("teacher" in roles or "admin" in roles):
            raise ForbiddenError("Teacher settings require the 'teacher' or 'admin' role.")

        if payload.admin_settings is not None and "admin" not in roles:
            raise ForbiddenError("Admin settings require the 'admin' role.")

        profile = await self._identity_repo.get_profile(principal.user_id)
        if profile is None:
            raise NotFoundError("User profile not found.")

        user_settings = await self._identity_repo.get_or_create_settings(principal.user_id)

        # Update profile fields if provided
        if any(
            v is not None
            for v in (
                payload.display_name,
                payload.curriculum,
                payload.grade_level,
                payload.onboarding_completed,
            )
        ):
            await self._identity_repo.update_profile(
                profile,
                display_name=payload.display_name,
                curriculum=payload.curriculum,
                grade_level=payload.grade_level,
                onboarding_completed=payload.onboarding_completed,
            )

        # Update avatar
        if payload.avatar_url is not None:
            user_settings.avatar_url = payload.avatar_url

        # Update locale
        if payload.locale is not None:
            user_settings.language = payload.locale.language
            user_settings.date_format = payload.locale.date_format
            user_settings.time_zone = payload.locale.time_zone

        # Update pedagogy
        if payload.pedagogy is not None:
            user_settings.tutor_tone = payload.pedagogy.tutor_tone
            user_settings.tutor_style = payload.pedagogy.tutor_style
            user_settings.tutor_depth = payload.pedagogy.tutor_depth
            user_settings.latex_auto_render = payload.pedagogy.latex_auto_render
            user_settings.code_execution_enabled = payload.pedagogy.code_execution_enabled

        # Update consent
        if payload.consent is not None:
            user_settings.disclaimer_accepted = payload.consent.disclaimer_accepted
            user_settings.cookie_consent = payload.consent.cookie_consent
            user_settings.cookie_categories = payload.consent.cookie_categories
            user_settings.analytics_consent = payload.consent.analytics_consent

        # Update custom preferences
        if payload.custom_preferences is not None:
            user_settings.custom_preferences = payload.custom_preferences

        # Update role-specific settings
        if payload.teacher_settings is not None:
            user_settings.teacher_settings = payload.teacher_settings.model_dump()
        if payload.admin_settings is not None:
            user_settings.admin_settings = payload.admin_settings.model_dump()

        user_settings.updated_at = datetime.now(UTC)

        # Write audit log
        self._s.add(
            AuditLog(
                id=uuid.uuid4(),
                actor_id=principal.user_id,
                action="settings.updated",
                subject_id=principal.user_id,
                request_id=request_id_ctx.get() or None,
                metadata_={"updated_fields": list(payload.model_fields_set)},
                created_at=datetime.now(UTC),
            )
        )

        await self._s.commit()
        await set_rls_user_context(self._s, principal.user_id)
        return await self.get_settings(principal)

    async def clear_chat_history(self, principal: AuthenticatedPrincipal) -> dict[str, Any]:
        """Delete all messages and conversation threads belonging strictly to the user."""
        msg_stmt = delete(Message).where(Message.user_id == principal.user_id)
        msg_res = await self._s.execute(msg_stmt)

        thread_stmt = delete(Conversation).where(Conversation.user_id == principal.user_id)
        thread_res = await self._s.execute(thread_stmt)

        self._s.add(
            AuditLog(
                id=uuid.uuid4(),
                actor_id=principal.user_id,
                action="settings.chat_history_cleared",
                subject_id=principal.user_id,
                request_id=request_id_ctx.get() or None,
                metadata_={
                    "deleted_messages": msg_res.rowcount,  # type: ignore[attr-defined]
                    "deleted_threads": thread_res.rowcount,  # type: ignore[attr-defined]
                },
                created_at=datetime.now(UTC),
            )
        )
        await self._s.commit()
        return {
            "cleared": True,
            "messages_deleted": msg_res.rowcount,  # type: ignore[attr-defined]
            "threads_deleted": thread_res.rowcount,  # type: ignore[attr-defined]
        }

    async def export_data(self, principal: AuthenticatedPrincipal) -> AccountExportResponse:
        """Export the authenticated user's personal and learning records."""
        user = await self._identity_repo.get_user_by_id(principal.user_id)
        if user is None:
            raise NotFoundError("User not found.")

        profile = await self._identity_repo.get_profile(principal.user_id)
        user_settings = await self._identity_repo.get_or_create_settings(principal.user_id)

        async def rows_for(model: Any) -> list[Any]:
            result = await self._s.execute(
                select(model)
                .where(model.user_id == principal.user_id)
                .order_by(model.created_at.asc())
            )
            return list(result.scalars().all())

        conversations = await rows_for(Conversation)
        messages = await rows_for(Message)
        notes = await rows_for(Note)
        note_chunks = await rows_for(NoteChunk)
        quizzes = await rows_for(Quiz)
        quiz_attempts = await rows_for(QuizAttempt)
        study_plans = await rows_for(StudyPlan)
        study_plan_items = await rows_for(StudyPlanItem)
        escalations = await rows_for(Escalation)
        feedback = await rows_for(MessageFeedback)
        revision_schedules = await rows_for(RevisionSchedule)
        notifications = await rows_for(Notification)
        payments = await rows_for(Payment)
        subscriptions = await rows_for(Subscription)
        wallet_entries = await rows_for(WalletLedgerEntry)
        teacher_applications = await rows_for(TeacherApplication)
        teacher_profiles = await rows_for(TeacherProfile)
        school_memberships = await rows_for(SchoolMembership)
        notification_logs = await rows_for(NotificationLog)
        wallet_accounts = await rows_for(WalletAccount)
        role_history = await rows_for(UserRoleHistory)
        assignment_result = await self._s.execute(
            select(TeacherStudentAssignment)
            .where(
                or_(
                    TeacherStudentAssignment.teacher_id == principal.user_id,
                    TeacherStudentAssignment.student_id == principal.user_id,
                )
            )
            .order_by(TeacherStudentAssignment.created_at.asc())
        )
        teacher_assignments = list(assignment_result.scalars().all())
        consent_result = await self._s.execute(
            select(GuardianConsent)
            .where(GuardianConsent.child_user_id == principal.user_id)
            .order_by(GuardianConsent.created_at.asc())
        )
        guardian_consents = list(consent_result.scalars().all())

        def timestamp(value: Any) -> str | None:
            return value.isoformat() if value is not None else None

        data = {
            "conversations": [
                {
                    "id": str(item.id),
                    "title": item.title,
                    "subject": item.subject,
                    "curriculum": item.curriculum,
                    "created_at": timestamp(item.created_at),
                    "updated_at": timestamp(item.updated_at),
                }
                for item in conversations
            ],
            "messages": [
                {
                    "id": str(item.id),
                    "conversation_id": str(item.conversation_id),
                    "role": item.role,
                    "content": item.content,
                    "parts": item.parts,
                    "status": item.status,
                    "usage": item.usage,
                    "created_at": timestamp(item.created_at),
                }
                for item in messages
            ],
            "notes": [
                {
                    "id": str(item.id),
                    "title": item.title,
                    "status": item.status,
                    "summary": item.summary,
                    "created_at": timestamp(item.created_at),
                    "updated_at": timestamp(item.updated_at),
                    "chunks": [
                        {
                            "chunk_index": chunk.chunk_index,
                            "content": chunk.content,
                        }
                        for chunk in note_chunks
                        if chunk.note_id == item.id
                    ],
                }
                for item in notes
            ],
            "quizzes": [
                {
                    "id": str(item.id),
                    "topic": item.topic,
                    "difficulty": item.difficulty,
                    "questions": item.questions,
                    "created_at": timestamp(item.created_at),
                }
                for item in quizzes
            ],
            "quiz_attempts": [
                {
                    "id": str(item.id),
                    "quiz_id": str(item.quiz_id),
                    "answers": item.answers,
                    "score": item.score,
                    "total": item.total,
                    "created_at": timestamp(item.created_at),
                }
                for item in quiz_attempts
            ],
            "study_plans": [
                {
                    "id": str(item.id),
                    "goal": item.goal,
                    "exam_date": item.exam_date.isoformat() if item.exam_date else None,
                    "created_at": timestamp(item.created_at),
                    "updated_at": timestamp(item.updated_at),
                }
                for item in study_plans
            ],
            "study_plan_items": [
                {
                    "id": str(item.id),
                    "study_plan_id": str(item.study_plan_id),
                    "scheduled_date": item.scheduled_date.isoformat(),
                    "subject": item.subject,
                    "topic": item.topic,
                    "duration_minutes": item.duration_minutes,
                    "completed": item.completed,
                }
                for item in study_plan_items
            ],
            "escalations": [
                {
                    "id": str(item.id),
                    "conversation_id": str(item.conversation_id),
                    "status": item.status,
                    "reason": item.reason,
                    "resolved_at": timestamp(item.resolved_at),
                    "created_at": timestamp(item.created_at),
                }
                for item in escalations
            ],
            "message_feedback": [
                {
                    "id": str(item.id),
                    "message_id": str(item.message_id),
                    "rating": item.rating,
                    "comment": item.comment,
                    "created_at": timestamp(item.created_at),
                }
                for item in feedback
            ],
            "revision_schedules": [
                {
                    "id": str(item.id),
                    "topic": item.topic,
                    "interval_days": item.interval_days,
                    "repetitions": item.repetitions,
                    "last_accuracy": item.last_accuracy,
                    "last_reviewed_at": timestamp(item.last_reviewed_at),
                    "next_review_at": timestamp(item.next_review_at),
                }
                for item in revision_schedules
            ],
            "notifications": [
                {
                    "id": str(item.id),
                    "title": item.title,
                    "body": item.body,
                    "type": item.type,
                    "link": item.link,
                    "read": item.read,
                    "created_at": timestamp(item.created_at),
                }
                for item in notifications
            ],
            "payments": [
                {
                    "id": str(item.id),
                    "amount_kes": item.amount_kes,
                    "plan_key": item.plan_key,
                    "status": item.status,
                    "provider_receipt": item.provider_receipt,
                    "created_at": timestamp(item.created_at),
                }
                for item in payments
            ],
            "subscriptions": [
                {
                    "id": str(item.id),
                    "plan_key": item.plan_key,
                    "status": item.status,
                    "expires_at": timestamp(item.expires_at),
                    "created_at": timestamp(item.created_at),
                }
                for item in subscriptions
            ],
            "wallet_ledger": [
                {
                    "id": str(item.id),
                    "delta_tokens": item.delta_tokens,
                    "entry_type": item.entry_type,
                    "created_at": timestamp(item.created_at),
                }
                for item in wallet_entries
            ],
            "wallet_accounts": [
                {"balance_tokens": item.balance_tokens, "created_at": timestamp(item.created_at)}
                for item in wallet_accounts
            ],
            "teacher_applications": [
                {
                    "id": str(item.id),
                    "application_type": item.application_type,
                    "school_id": str(item.school_id) if item.school_id else None,
                    "school_name": item.school_name,
                    "subjects": item.subjects,
                    "qualifications": item.qualifications,
                    "years_experience": item.years_experience,
                    "professional_bio": item.professional_bio,
                    "status": item.status,
                    "submitted_at": timestamp(item.submitted_at),
                    "reviewed_at": timestamp(item.reviewed_at),
                    "review_note": item.review_note,
                }
                for item in teacher_applications
            ],
            "teacher_profiles": [
                {
                    "application_type": item.application_type,
                    "school_id": str(item.school_id) if item.school_id else None,
                    "subjects": item.subjects,
                    "qualifications": item.qualifications,
                    "years_experience": item.years_experience,
                    "professional_bio": item.professional_bio,
                    "verification_status": item.verification_status,
                    "approved_at": timestamp(item.approved_at),
                }
                for item in teacher_profiles
            ],
            "school_memberships": [
                {
                    "id": str(item.id),
                    "school_id": str(item.school_id),
                    "member_role": item.member_role,
                    "status": item.status,
                    "reviewed_at": timestamp(item.reviewed_at),
                    "review_note": item.review_note,
                }
                for item in school_memberships
            ],
            "teacher_student_assignments": [
                {
                    "id": str(item.id),
                    "teacher_id": str(item.teacher_id),
                    "student_id": str(item.student_id),
                    "school_id": str(item.school_id) if item.school_id else None,
                    "status": item.status,
                    "accepted_at": timestamp(item.accepted_at),
                    "ended_at": timestamp(item.ended_at),
                }
                for item in teacher_assignments
            ],
            "guardian_consents": [
                {
                    "id": str(item.id),
                    "guardian_email": item.guardian_email,
                    "guardian_name": item.guardian_name,
                    "relationship": item.relationship,
                    "status": item.status,
                    "policy_version": item.policy_version,
                    "verified_at": timestamp(item.verified_at),
                    "expires_at": timestamp(item.expires_at),
                }
                for item in guardian_consents
            ],
            "notification_logs": [
                {
                    "channel": item.channel,
                    "status": item.status,
                    "error_category": item.error_category,
                    "created_at": timestamp(item.created_at),
                }
                for item in notification_logs
            ],
            "role_history": [
                {
                    "previous_role": item.previous_role,
                    "new_role": item.new_role,
                    "reason": item.reason,
                    "created_at": timestamp(item.created_at),
                }
                for item in role_history
            ],
        }

        t_count = len(conversations)
        n_count = len(notes)
        q_count = len(quizzes)
        p_count = len(study_plans)

        return AccountExportResponse(
            exported_at=datetime.now(UTC),
            user_id=principal.user_id,
            email=user.email,
            roles=list(principal.roles),
            profile={
                "display_name": profile.display_name if profile else None,
                "curriculum": profile.curriculum if profile else None,
                "grade_level": profile.grade_level if profile else None,
                "preferences": profile.preferences if profile else {},
                "settings": {
                    "language": user_settings.language,
                    "date_format": user_settings.date_format,
                    "time_zone": user_settings.time_zone,
                    "tutor_tone": user_settings.tutor_tone,
                    "tutor_style": user_settings.tutor_style,
                    "tutor_depth": user_settings.tutor_depth,
                    "avatar_url": user_settings.avatar_url,
                    "custom_preferences": user_settings.custom_preferences,
                    "analytics_consent": user_settings.analytics_consent,
                },
            },
            threads_count=t_count,
            notes_count=n_count,
            quizzes_count=q_count,
            plans_count=p_count,
            data=data,
        )

    async def request_account_deletion_otp(
        self, principal: AuthenticatedPrincipal
    ) -> dict[str, str]:
        """
        Generate a secure 6-digit OTP, cache its SHA-256 hash, and email it to the user.
        Admins cannot request self-deletion.
        """
        if "admin" in set(principal.roles):
            raise ForbiddenError("Admin accounts cannot be self-deleted via automated OTP flow.")

        user = await self._identity_repo.get_user_by_id(principal.user_id)
        if user is None or not user.email:
            raise NotFoundError("User email not found for dispatching deletion OTP.")

        # Generate 6-digit numeric OTP
        otp_number = secrets.randbelow(900_000) + 100_000
        otp = str(otp_number)
        otp_hash = hashlib.sha256(otp.encode("utf-8")).hexdigest()

        # Production deletion challenges must be shared across API instances.
        cache_key = f"deletion_otp:{principal.user_id}"
        expires_at = datetime.now(UTC).timestamp() + DELETION_OTP_TTL_SECONDS
        if self._cache is not None:
            try:
                await self._cache.set_json_required(
                    cache_key,
                    {"hash": otp_hash, "attempts": 0},
                    ttl_seconds=DELETION_OTP_TTL_SECONDS,
                )
            except Exception as exc:
                logger.exception("Could not persist account deletion challenge")
                raise ServiceUnavailableError(
                    "Account deletion verification is temporarily unavailable."
                ) from exc
        elif settings.environment.lower() in {"production", "prod"}:
            raise ServiceUnavailableError(
                "Account deletion verification is temporarily unavailable."
            )
        else:
            _IN_MEMORY_DELETION_OTPS[principal.user_id] = (otp_hash, expires_at, 0)

        # Send email via EmailService
        html_content = (
            f"<div style='font-family: sans-serif; max-width: 500px; "
            f"margin: auto; padding: 20px;'>"
            f"<h2>Account Deletion Confirmation</h2>"
            f"<p>You requested to deactivate your GilaniAI account and erase your personal "
            f"learning data.</p>"
            f"<p>Use the following 6-digit verification code to confirm deletion:</p>"
            f"<div style='font-size: 28px; font-weight: bold; letter-spacing: 4px; "
            f"background: #fee2e2; color: #b91c1c; padding: 12px 24px; text-align: center; "
            f"border-radius: 8px; margin: 20px 0;'>{otp}</div>"
            f"<p>This code will expire in <strong>10 minutes</strong>. "
            f"If you did not request this, please change your password immediately.</p>"
            f"</div>"
        )
        plain_text = (
            f"GilaniAI Account Deactivation and Data Deletion\n\n"
            f"Your verification code is: {otp}\n\n"
            f"This code expires in 10 minutes. If you did not make this request, ignore this email."
        )

        delivered = await self._email_service.send_email(
            to=user.email,
            subject="GilaniAI: Confirm Account Deletion",
            html_content=html_content,
            plain_text=plain_text,
            user_id=principal.user_id,
        )
        if not delivered:
            if self._cache is not None:
                await self._cache.delete(cache_key)
            else:
                _IN_MEMORY_DELETION_OTPS.pop(principal.user_id, None)
            raise ServiceUnavailableError(
                "The verification email could not be delivered. Please try again later."
            )

        logger.info("Account deletion OTP sent to user %s", principal.user_id)
        return {
            "status": "otp_sent",
            "message": "A 6-digit verification code has been dispatched to your email address.",
        }

    async def confirm_delete_account(
        self, principal: AuthenticatedPrincipal, otp: str
    ) -> AccountDeletionResponse:
        """
        Verify the deletion OTP, erase private learning data, and retain only
        pseudonymized financial/audit records required for reconciliation.
        """
        if "admin" in set(principal.roles):
            raise ForbiddenError("Admin accounts cannot be deleted.")

        cache_key = f"deletion_otp:{principal.user_id}"
        expected_hash: str | None = None
        attempts = 0
        expires_at = datetime.now(UTC).timestamp() + DELETION_OTP_TTL_SECONDS

        if self._cache is not None:
            try:
                cached_data = await self._cache.get_json_required(cache_key)
            except Exception as exc:
                logger.exception("Could not load account deletion challenge")
                raise ServiceUnavailableError(
                    "Account deletion verification is temporarily unavailable."
                ) from exc
            if isinstance(cached_data, dict):
                expected_hash = cached_data.get("hash")
                attempts = int(cached_data.get("attempts", 0))
        else:
            in_mem = _IN_MEMORY_DELETION_OTPS.get(principal.user_id)
            if in_mem:
                expected_hash, expires_at, attempts = in_mem
                if datetime.now(UTC).timestamp() > expires_at:
                    _IN_MEMORY_DELETION_OTPS.pop(principal.user_id, None)
                    expected_hash = None

        if not expected_hash:
            raise BadRequestError("Verification code has expired or was not requested.")
        if attempts >= MAX_DELETION_OTP_ATTEMPTS:
            raise BadRequestError("Too many incorrect codes. Request a new verification code.")

        candidate_hash = hashlib.sha256(otp.strip().encode("utf-8")).hexdigest()
        if not secrets.compare_digest(candidate_hash, expected_hash):
            attempts += 1
            if self._cache is not None:
                remaining_ttl = max(1, int(expires_at - datetime.now(UTC).timestamp()))
                try:
                    await self._cache.set_json_required(
                        cache_key,
                        {"hash": expected_hash, "attempts": attempts},
                        ttl_seconds=remaining_ttl,
                    )
                except Exception as exc:
                    logger.exception("Could not update account deletion challenge attempts")
                    raise ServiceUnavailableError(
                        "Account deletion verification is temporarily unavailable."
                    ) from exc
            else:
                _IN_MEMORY_DELETION_OTPS[principal.user_id] = (
                    expected_hash,
                    expires_at,
                    attempts,
                )
            if attempts >= MAX_DELETION_OTP_ATTEMPTS:
                if self._cache is not None:
                    await self._cache.delete(cache_key)
                else:
                    _IN_MEMORY_DELETION_OTPS.pop(principal.user_id, None)
                raise BadRequestError("Too many incorrect codes. Request a new verification code.")
            raise BadRequestError("Invalid verification code. Please check your email.")

        user = await self._identity_repo.get_user_by_id(principal.user_id)
        if user is None or user.status != "active":
            raise NotFoundError("Active account not found.")

        identities_result = await self._s.execute(
            select(UserIdentity).where(UserIdentity.user_id == principal.user_id)
        )
        identities = list(identities_result.scalars().all())
        storage_result = await self._s.execute(
            select(Note.storage_key).where(
                Note.user_id == principal.user_id,
                Note.storage_key.is_not(None),
            )
        )
        storage_keys = [key for key in storage_result.scalars().all() if key]
        now = datetime.now(UTC)

        # Keep the identity row as a tombstone because payment/subscription and
        # wallet ledgers intentionally RESTRICT physical user deletion. This
        # also ensures old provider subjects cannot provision a fresh account.
        account_email = user.email
        user.status = "deleted"
        user.email = None
        user.email_verified_at = None
        user.tokens_valid_after = now
        for identity in identities:
            identity.email = None

        # Remove user-owned educational and operational data. Cascades remove
        # message/quiz/plan children and vector chunks; global curriculum data
        # is never touched.
        for model in (
            Conversation,
            Note,
            Quiz,
            StudyPlan,
            RevisionSchedule,
            Notification,
            TeacherApplication,
            TeacherProfile,
            SchoolMembership,
            UserProfile,
            UserSettings,
        ):
            await self._s.execute(delete(model).where(model.user_id == principal.user_id))
        await self._s.execute(
            delete(GuardianConsent).where(GuardianConsent.child_user_id == principal.user_id)
        )
        await self._s.execute(
            delete(TeacherStudentAssignment).where(
                or_(
                    TeacherStudentAssignment.teacher_id == principal.user_id,
                    TeacherStudentAssignment.student_id == principal.user_id,
                )
            )
        )

        # Preserve role history but revoke every active privilege.
        await self._s.execute(
            update(UserRole)
            .where(UserRole.user_id == principal.user_id, UserRole.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        # Delivery logs retain aggregate operational value without identifying
        # the deleted account. Financial records remain linked to the tombstone.
        await self._s.execute(
            update(NotificationLog)
            .where(NotificationLog.user_id == principal.user_id)
            .values(user_id=None)
        )
        await self._s.execute(
            update(Payment).where(Payment.user_id == principal.user_id).values(phone_number=None)
        )
        if account_email:
            await self._s.execute(
                update(NewsletterSubscriber)
                .where(NewsletterSubscriber.email == account_email)
                .values(
                    email=f"deleted-{uuid.uuid4().hex}@invalid.example",
                    subscribed=False,
                )
            )
            await self._s.execute(
                update(OutboxEvent)
                .where(
                    OutboxEvent.status == "pending",
                    OutboxEvent.payload["email"].astext == account_email,
                )
                .values(status="cancelled", payload={"cancelled_reason": "account_deleted"})
            )

        await self._s.execute(
            update(OutboxEvent)
            .where(
                OutboxEvent.status == "pending",
                OutboxEvent.payload["user_id"].astext == str(principal.user_id),
            )
            .values(status="cancelled", payload={"cancelled_reason": "account_deleted"})
        )
        await self._s.execute(
            update(WalletAccount)
            .where(WalletAccount.user_id == principal.user_id)
            .values(balance_tokens=0)
        )
        await self._s.execute(
            update(Subscription)
            .where(
                Subscription.user_id == principal.user_id,
                Subscription.status == "active",
            )
            .values(status="cancelled")
        )

        # The Auth provider deletion is retried by the transactional outbox.
        # It runs after this transaction commits, so provider downtime cannot
        # restore app access or cause the personal-data purge to be rolled back.
        self._s.add(
            OutboxEvent(
                id=uuid.uuid4(),
                event_type="identity.delete_auth_user",
                payload={
                    "user_id": str(principal.user_id),
                    "identities": [
                        {"issuer": item.issuer, "subject": item.subject} for item in identities
                    ],
                    "storage_keys": storage_keys,
                },
                status="pending",
                attempts=0,
                next_attempt_at=now,
            )
        )
        self._s.add(
            AuditLog(
                id=uuid.uuid4(),
                actor_id=None,
                action="account.deleted",
                subject_id=principal.user_id,
                request_id=request_id_ctx.get() or None,
                metadata_={
                    "reason": "user_confirmed_via_email_otp",
                    "financial_records_retained": True,
                },
                created_at=now,
            )
        )

        await self._s.commit()
        if self._cache is not None:
            await self._cache.delete(cache_key)
        else:
            _IN_MEMORY_DELETION_OTPS.pop(principal.user_id, None)
        invalidate_principal_cache(principal.user_id)

        logger.info("Account %s privacy deletion completed", principal.user_id)
        return AccountDeletionResponse(
            deleted=True,
            user_id=principal.user_id,
            message=(
                "Your account is deactivated and personal learning data has been deleted. "
                "Financial and security records are retained only where required; "
                "authentication-provider deletion is queued for retry."
            ),
        )
