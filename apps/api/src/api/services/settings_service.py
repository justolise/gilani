"""
Settings Domain Service.

Owns all settings reads, updates, role filtering, audit logging,
history clearance, data export, and OTP-confirmed account deletion.
All settings are stored permanently in the identity.user_settings DB table.
"""

from __future__ import annotations

import hashlib
import logging
import re
import secrets
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, inspect, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.client import SupabaseAuthClient
from api.auth.provisioning import AuthenticatedPrincipal, invalidate_principal_cache
from api.core.cache import CacheService
from api.core.errors import (
    BadRequestError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
    request_id_ctx,
)
from api.db.models.analytics import AnalyticsEvent
from api.db.models.audit import AuditLog
from api.db.models.commerce import (
    OutboxEvent,
    Payment,
    Subscription,
    WalletAccount,
    WalletLedgerEntry,
)
from api.db.models.communications import (
    ContactMessage,
    NewsletterSubscriber,
    Notification,
    NotificationLog,
    RevisionReminderDelivery,
)
from api.db.models.identity import (
    AccountDeletionRequest,
    GuardianConsent,
    School,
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
from api.db.models.knowledge import GlobalNote, Note, NoteChunk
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

_SENSITIVE_EXPORT_FIELDS = {
    "access_token",
    "api_key",
    "api_secret",
    "authorization",
    "client_secret",
    "embedding",
    "id_token",
    "jwt",
    "mfa_secret",
    "otp",
    "otp_hash",
    "password",
    "password_hash",
    "private_key",
    "refresh_token",
    "secret",
    "service_role_key",
    "session_token",
    "token",
    "token_hash",
}


def _is_sensitive_export_field(name: str) -> bool:
    normalized = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    return (
        normalized in _SENSITIVE_EXPORT_FIELDS
        or normalized.endswith("_token")
        or normalized.startswith("token_")
        or any(
            marker in normalized
            for marker in ("password", "secret", "credential", "private_key", "authorization")
        )
    )


def _sanitize_export_value(value: Any) -> Any:
    """Recursively remove credentials and one-time secrets from exported JSON."""
    if isinstance(value, dict):
        return {
            str(key): _sanitize_export_value(item)
            for key, item in value.items()
            if not _is_sensitive_export_field(str(key))
        }
    if isinstance(value, list):
        return [_sanitize_export_value(item) for item in value]
    if isinstance(value, tuple):
        return [_sanitize_export_value(item) for item in value]
    return value


class SettingsService:
    """Manages role-aware settings, preferences, and account management."""

    def __init__(
        self,
        session: AsyncSession,
        cache: CacheService | None = None,
        email_service: EmailService | None = None,
        auth_client: SupabaseAuthClient | None = None,
    ) -> None:
        self._s = session
        self._identity_repo = IdentityRepository(session)
        self._cache = cache
        self._email_service = email_service or EmailService(session)
        self._auth_client = auth_client or SupabaseAuthClient()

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
        """Export the authenticated user's actual records, not just aggregate counts."""
        user = await self._identity_repo.get_user_by_id(principal.user_id)
        if user is None:
            raise NotFoundError("User not found.")

        profile = await self._identity_repo.get_profile(principal.user_id)
        user_settings = await self._identity_repo.get_or_create_settings(principal.user_id)

        async def own_records(
            model: Any, owner_field: str = "user_id", owner_value: Any = None
        ) -> list[dict[str, Any]]:
            result = await self._s.execute(
                select(model).where(
                    getattr(model, owner_field)
                    == (principal.user_id if owner_value is None else owner_value)
                )
            )
            rows = result.scalars().all()
            records: list[dict[str, Any]] = []
            for row in rows:
                record: dict[str, Any] = {}
                for attribute in inspect(model).column_attrs:
                    column_name = attribute.columns[0].name
                    if _is_sensitive_export_field(column_name):
                        continue
                    record[column_name] = _sanitize_export_value(getattr(row, attribute.key))
                records.append(record)
            return records

        assignment_result = await self._s.execute(
            select(TeacherStudentAssignment).where(
                or_(
                    TeacherStudentAssignment.teacher_id == principal.user_id,
                    TeacherStudentAssignment.student_id == principal.user_id,
                )
            )
        )
        assignments = assignment_result.scalars().all()
        assignment_records = [
            {
                column.name: _sanitize_export_value(getattr(row, column.key))
                for column in TeacherStudentAssignment.__table__.columns
                if not _is_sensitive_export_field(column.name)
            }
            for row in assignments
        ]

        records = {
            "conversations": await own_records(Conversation),
            "messages": await own_records(Message),
            "message_feedback": await own_records(MessageFeedback),
            "escalations": await own_records(Escalation),
            "quizzes": await own_records(Quiz),
            "quiz_attempts": await own_records(QuizAttempt),
            "study_plans": await own_records(StudyPlan),
            "study_plan_items": await own_records(StudyPlanItem),
            "revision_schedules": await own_records(RevisionSchedule),
            "notes": await own_records(Note),
            "note_chunks": await own_records(NoteChunk),
            "roles": await own_records(UserRole),
            "role_history": await own_records(UserRoleHistory),
            "teacher_student_assignments": assignment_records,
            "schools_created": await own_records(School, "created_by"),
            "shared_resources_uploaded": await own_records(GlobalNote, "uploaded_by"),
            "guardian_consents": await own_records(GuardianConsent, "child_user_id"),
            "teacher_applications": await own_records(TeacherApplication),
            "teacher_profiles": await own_records(TeacherProfile),
            "school_memberships": await own_records(SchoolMembership),
            "notifications": await own_records(Notification),
            "notification_logs": await own_records(NotificationLog),
            "revision_reminder_deliveries": await own_records(RevisionReminderDelivery),
            "contact_messages": await own_records(ContactMessage, "email", user.email),
            "newsletter_subscriptions": await own_records(
                NewsletterSubscriber, "email", user.email
            ),
            "analytics_events": await own_records(AnalyticsEvent),
            "audit_events": await own_records(AuditLog, "actor_id"),
            "audit_subject_events": await own_records(AuditLog, "subject_id"),
            "payments": await own_records(Payment),
            "subscriptions": await own_records(Subscription),
            "wallet_accounts": await own_records(WalletAccount),
            "wallet_ledger_entries": await own_records(WalletLedgerEntry),
        }

        return AccountExportResponse(
            exported_at=datetime.now(UTC),
            user_id=principal.user_id,
            email=user.email,
            roles=list(principal.roles),
            profile={
                "display_name": profile.display_name if profile else None,
                "curriculum": profile.curriculum if profile else None,
                "grade_level": profile.grade_level if profile else None,
                "preferences": _sanitize_export_value(profile.preferences if profile else {}),
                "settings": {
                    "language": user_settings.language,
                    "date_format": user_settings.date_format,
                    "time_zone": user_settings.time_zone,
                    "tutor_tone": user_settings.tutor_tone,
                    "tutor_style": user_settings.tutor_style,
                    "tutor_depth": user_settings.tutor_depth,
                    "avatar_url": user_settings.avatar_url,
                    "teacher_settings": _sanitize_export_value(user_settings.teacher_settings),
                    "admin_settings": _sanitize_export_value(user_settings.admin_settings),
                    "custom_preferences": _sanitize_export_value(user_settings.custom_preferences),
                    "consent": {
                        "disclaimer_accepted": user_settings.disclaimer_accepted,
                        "cookie_consent": user_settings.cookie_consent,
                        "cookie_categories": user_settings.cookie_categories,
                        "analytics_consent": user_settings.analytics_consent,
                    },
                },
            },
            threads_count=len(records["conversations"]),
            notes_count=len(records["notes"]),
            quizzes_count=len(records["quizzes"]),
            plans_count=len(records["study_plans"]),
            records=records,
        )

    async def request_account_deletion_otp(
        self, principal: AuthenticatedPrincipal
    ) -> dict[str, str]:
        """Send a rate-limited, single-use deletion code using Redis only."""
        if "admin" in set(principal.roles):
            raise ForbiddenError("Admin accounts cannot be self-deleted via automated OTP flow.")

        if self._cache is None:
            raise ServiceUnavailableError("Account deletion is temporarily unavailable.")

        user = await self._identity_repo.get_user_by_id(principal.user_id)
        if user is None or not user.email:
            raise NotFoundError("User email not found for dispatching deletion OTP.")

        cooldown = await self._cache.set_json_if_absent(
            f"deletion_otp_cooldown:{principal.user_id}",
            {"requested": True},
            ttl_seconds=60,
        )
        if cooldown is None:
            raise ServiceUnavailableError("Account deletion is temporarily unavailable.")
        if not cooldown:
            raise BadRequestError("Please wait before requesting another deletion code.")

        otp = str(secrets.randbelow(900_000) + 100_000)
        otp_hash = hashlib.sha256(otp.encode("utf-8")).hexdigest()
        stored = await self._cache.set_json(
            f"deletion_otp:{principal.user_id}",
            {"hash": otp_hash},
            ttl_seconds=DELETION_OTP_TTL_SECONDS,
        )
        if not stored:
            await self._cache.delete(f"deletion_otp_cooldown:{principal.user_id}")
            raise ServiceUnavailableError("Account deletion is temporarily unavailable.")

        html_content = (
            "<div style='font-family: sans-serif; max-width: 500px; margin: auto; padding: 20px;'>"
            "<h2>Account Deletion Confirmation</h2>"
            "<p>You requested to permanently delete your GilaniAI account.</p>"
            "<p>Use the following 6-digit verification code to confirm deletion:</p>"
            f"<div style='font-size: 28px; font-weight: bold; letter-spacing: 4px; "
            f"background: #fee2e2; color: #b91c1c; padding: 12px 24px; text-align: center; "
            f"border-radius: 8px; margin: 20px 0;'>{otp}</div>"
            "<p>This code expires in <strong>10 minutes</strong>. "
            "If you did not request this, ignore this email.</p></div>"
        )
        plain_text = (
            f"GilaniAI Account Deletion\n\nYour verification code is: {otp}\n\n"
            "This code expires in 10 minutes. If you did not make this request, ignore this email."
        )

        sent = await self._email_service.send_email(
            to=user.email,
            subject="GilaniAI: Confirm Account Deletion",
            html_content=html_content,
            plain_text=plain_text,
            user_id=principal.user_id,
        )
        if not sent:
            await self._cache.delete(f"deletion_otp:{principal.user_id}")
            await self._cache.delete(f"deletion_otp_cooldown:{principal.user_id}")
            raise ServiceUnavailableError(
                "The account deletion confirmation email could not be delivered. Please try again."
            )

        logger.info("Account deletion OTP sent to user %s", principal.user_id)
        return {
            "status": "otp_sent",
            "message": "A 6-digit verification code has been dispatched to your email address.",
        }

    async def confirm_delete_account(
        self,
        principal: AuthenticatedPrincipal,
        otp: str,
        *,
        otp_preverified: bool = False,
        commit: bool = True,
    ) -> AccountDeletionResponse:
        """
        Disable the account, erase user-owned learning/profile data, and retain
        pseudonymous financial and immutable audit records where required.
        """
        if "admin" in set(principal.roles):
            raise ForbiddenError("Admin accounts cannot be deleted.")

        cache_key = f"deletion_otp:{principal.user_id}"
        if not otp_preverified:
            if self._cache is None:
                raise ServiceUnavailableError("Account deletion is temporarily unavailable.")
            candidate_hash = hashlib.sha256(otp.strip().encode("utf-8")).hexdigest()
            consumed = await self._cache.compare_and_delete_json_field(
                cache_key, "hash", candidate_hash
            )
            if consumed is None:
                raise ServiceUnavailableError("Account deletion is temporarily unavailable.")
            if not consumed:
                attempts = await self._cache.increment_counter(
                    f"deletion_otp_attempts:{principal.user_id}",
                    ttl_seconds=DELETION_OTP_TTL_SECONDS,
                )
                if attempts is None:
                    raise ServiceUnavailableError("Account deletion is temporarily unavailable.")
                if attempts >= 5:
                    await self._cache.delete(cache_key)
                raise BadRequestError("Invalid or expired verification code.")

        user = await self._identity_repo.get_user_by_id(principal.user_id)
        if user is None:
            raise NotFoundError("User account not found.")

        if not otp_preverified:
            if user.status != "active":
                raise BadRequestError("This account already has a deletion request in progress.")
            now = datetime.now(UTC)
            status_token = secrets.token_urlsafe(32)
            status_token_hash = hashlib.sha256(status_token.encode("utf-8")).hexdigest()
            outbox_event_id = uuid.uuid4()
            self._s.add(
                OutboxEvent(
                    id=outbox_event_id,
                    event_type="account.deletion.execute",
                    payload={
                        "user_id": str(principal.user_id),
                        "requested_at": now.isoformat(),
                        "status_token_hash": status_token_hash,
                    },
                    status="pending",
                    attempts=0,
                    next_attempt_at=None,
                    processed_at=None,
                    processing_stage="queued",
                    created_at=now,
                )
            )
            self._s.add(
                AccountDeletionRequest(
                    id=uuid.uuid4(),
                    user_id=principal.user_id,
                    outbox_event_id=outbox_event_id,
                    status="queued",
                    processing_stage="queued",
                    idempotency_key=f"account-deletion:{principal.user_id}:{outbox_event_id}",
                    status_token_hash=status_token_hash,
                    requested_by_user_id=principal.user_id,
                    reason="user_confirmed_via_email_otp",
                    attempts=0,
                    confirmed_at=now,
                    created_at=now,
                )
            )
            self._s.add(
                AuditLog(
                    id=uuid.uuid4(),
                    actor_id=principal.user_id,
                    action="account.deletion.pending",
                    subject_id=principal.user_id,
                    request_id=request_id_ctx.get() or None,
                    metadata_={
                        "reason": "user_confirmed_via_email_otp",
                        "status": "pending",
                        "provider_cleanup_is_retryable": True,
                    },
                    created_at=now,
                )
            )
            user.status = "deletion_pending"
            user.tokens_valid_after = now
            user.updated_at = now
            await self._s.commit()
            if self._cache is not None:
                await self._cache.delete(f"deletion_otp_attempts:{principal.user_id}")
                await self._cache.delete(f"deletion_otp_cooldown:{principal.user_id}")
                await self._cache.delete_prefix(f"user:{principal.user_id}:")
                await self._cache.delete_prefix(f"principal:{principal.user_id}:")
            invalidate_principal_cache(principal.user_id)
            logger.info("Account %s queued for deletion finalization", principal.user_id)
            return AccountDeletionResponse(
                deleted=False,
                user_id=principal.user_id,
                message=(
                    "Your deletion request is confirmed. Your account has been disabled, "
                    "and secure removal of linked data is being finalized."
                ),
                status_token=status_token,
            )

        # Purge private uploaded objects before removing their database references.
        # Object keys are always reconstructed inside this user's storage namespace.
        note_keys_result = await self._s.execute(
            select(Note.storage_key).where(
                Note.user_id == principal.user_id,
                Note.storage_key.is_not(None),
            )
        )
        storage_keys = {key for key in note_keys_result.scalars().all() if key}
        message_parts_result = await self._s.execute(
            select(Message.parts).where(Message.user_id == principal.user_id)
        )
        for parts in message_parts_result.scalars().all():
            if not isinstance(parts, list):
                continue
            for part in parts:
                if not isinstance(part, dict):
                    continue
                file_id = part.get("file_id")
                if isinstance(file_id, str):
                    try:
                        parsed_file_id = uuid.UUID(file_id)
                    except ValueError:
                        continue
                    storage_keys.add(f"chat-attachments/{principal.user_id}/{parsed_file_id}")

        if storage_keys:
            from api.storage.factory import get_storage_adapter

            storage = get_storage_adapter()
            try:
                # Sweep complete user namespaces first so abandoned uploads that
                # never reached a database row are removed as well.
                for namespace in ("notes", "chat-attachments"):
                    await storage.delete_prefix(prefix=f"{namespace}/{principal.user_id}/")
                for key in sorted(storage_keys):
                    await storage.delete_object(key=key)
            except Exception as exc:
                logger.exception("Account data storage purge failed for %s", principal.user_id)
                raise ServiceUnavailableError(
                    "Account data could not be fully removed from file storage. Please retry."
                ) from exc

        # Remove upstream Supabase identities before changing local identity state.
        # A provider failure aborts the operation so the user is not told deletion
        # succeeded while their external login remains active.
        identity_result = await self._s.execute(
            select(UserIdentity).where(UserIdentity.user_id == principal.user_id)
        )
        identities = identity_result.scalars().all()
        if not identities:
            raise BadRequestError(
                "The account's external login identity could not be verified for deletion. "
                "Please contact support."
            )
        for identity in identities:
            try:
                auth_user_id = uuid.UUID(identity.subject)
            except (ValueError, TypeError) as exc:
                raise BadRequestError(
                    "A linked identity requires support-assisted deletion. Contact support."
                ) from exc
            await self._auth_client.delete_user(str(auth_user_id))

        now = datetime.now(UTC)
        original_email = user.email

        # Immutable audit evidence deliberately survives account anonymization.
        self._s.add(
            AuditLog(
                id=uuid.uuid4(),
                actor_id=principal.user_id,
                action="account.deleted",
                subject_id=principal.user_id,
                request_id=request_id_ctx.get() or None,
                metadata_={
                    "reason": "user_confirmed_via_email_otp",
                    "financial_records_retained": True,
                    "personal_profile_data_erased": True,
                },
                created_at=now,
            )
        )

        # Remove user-owned learning content and derived indexes.
        for model in (
            AnalyticsEvent,
            MessageFeedback,
            Escalation,
            Message,
            Conversation,
            QuizAttempt,
            Quiz,
            StudyPlanItem,
            StudyPlan,
            RevisionSchedule,
            NoteChunk,
            Note,
        ):
            await self._s.execute(delete(model).where(model.user_id == principal.user_id))

        # Remove role-specific identity and school relationship data, but keep
        # the school itself and null its creator reference.
        await self._s.execute(
            update(School).where(School.created_by == principal.user_id).values(created_by=None)
        )
        if original_email:
            await self._s.execute(
                update(School)
                .where(School.contact_email == original_email)
                .values(contact_email=None)
            )
        await self._s.execute(
            update(GlobalNote)
            .where(GlobalNote.uploaded_by == principal.user_id)
            .values(uploaded_by=None)
        )
        await self._s.execute(
            delete(TeacherStudentAssignment).where(
                (TeacherStudentAssignment.teacher_id == principal.user_id)
                | (TeacherStudentAssignment.student_id == principal.user_id)
            )
        )
        # Retain guardian-consent evidence, but erase guardian identifiers and
        # invalidate the one-time consent token for this account and its contacts.
        consent_identity_filters = [GuardianConsent.child_user_id == principal.user_id]
        if original_email:
            consent_identity_filters.append(GuardianConsent.guardian_email == original_email)
        consent_rows = await self._s.execute(
            select(GuardianConsent).where(or_(*consent_identity_filters))
        )
        for consent in consent_rows.scalars().all():
            consent.guardian_email = f"deleted+{principal.user_id}@deleted.invalid"
            consent.guardian_name = None
            consent.token_hash = hashlib.sha256(
                f"deleted-consent:{consent.id}".encode()
            ).hexdigest()

        await self._s.execute(
            update(Escalation)
            .where(Escalation.reviewer_id == principal.user_id)
            .values(reviewer_id=None, updated_at=now)
        )
        await self._s.execute(
            delete(Notification).where(Notification.student_id == principal.user_id)
        )
        for model in (
            SchoolMembership,
            TeacherApplication,
            TeacherProfile,
            Notification,
            NotificationLog,
            RevisionReminderDelivery,
            UserRole,
            UserIdentity,
            UserProfile,
            UserSettings,
        ):
            await self._s.execute(delete(model).where(model.user_id == principal.user_id))

        if original_email:
            await self._s.execute(
                delete(ContactMessage).where(ContactMessage.email == original_email)
            )
            await self._s.execute(
                delete(NewsletterSubscriber).where(NewsletterSubscriber.email == original_email)
            )

        # Suppress pending events that could still contain the deleted user's data.
        outbox_identity_filters = [
            OutboxEvent.payload["user_id"].astext == str(principal.user_id),
            OutboxEvent.payload["teacher_id"].astext == str(principal.user_id),
            OutboxEvent.payload["student_id"].astext == str(principal.user_id),
        ]
        if original_email:
            outbox_identity_filters.append(OutboxEvent.payload["email"].astext == original_email)
        await self._s.execute(
            update(OutboxEvent)
            .where(
                or_(*outbox_identity_filters),
                OutboxEvent.event_type != "account.deletion.execute",
            )
            .values(
                payload={"suppressed": True, "reason": "account_deleted"},
                status="processed",
                next_attempt_at=None,
                processed_at=now,
            )
        )

        # Keep the stable internal ID for payment/ledger foreign keys and audit
        # references, but remove direct account identifiers and revoke all sessions.
        user.email = None
        user.email_verified_at = None
        user.status = "deleted"
        user.tokens_valid_after = now
        user.updated_at = now

        # Phone numbers are not needed to reconcile a completed payment; provider
        # receipts, amounts, ledger entries and immutable audit references remain.
        await self._s.execute(
            update(Payment).where(Payment.user_id == principal.user_id).values(phone_number=None)
        )

        if self._cache is not None:
            await self._cache.delete(cache_key)
            await self._cache.delete(f"deletion_otp_attempts:{principal.user_id}")
            await self._cache.delete(f"deletion_otp_cooldown:{principal.user_id}")
            await self._cache.delete_prefix(f"user:{principal.user_id}:")
            await self._cache.delete_prefix(f"principal:{principal.user_id}:")

        if commit:
            await self._s.commit()
            invalidate_principal_cache(principal.user_id)
        if commit:
            logger.info("Account %s successfully anonymized and disabled", principal.user_id)

        return AccountDeletionResponse(
            deleted=True,
            user_id=principal.user_id,
            message=(
                "Your account has been disabled and profile and learning data erased. "
                "Financial transaction and audit records required for reconciliation "
                "or accountability are retained without your email or phone number."
            ),
        )
