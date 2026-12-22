"""
Notifications & Messaging Service.

Encapsulates all business logic for:
  - In-app notification inbox queries and read-state management
  - Web push notification subscriptions
  - Periodic weekly study digest email dispatching
  - Role-gated targeted notification emails (teacher reply, study reminder)
"""

from __future__ import annotations

import logging
import re
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.provisioning import AuthenticatedPrincipal
from api.core.errors import BadRequestError, ForbiddenError, NotFoundError
from api.db.models.communications import Notification
from api.db.models.identity import User, UserProfile, UserSettings
from api.db.models.knowledge import Note
from api.db.models.learning import Escalation, Message
from api.db.repositories.identity_repository import IdentityRepository
from api.db.session import set_rls_service_context
from api.email.templates import base_email_template, escape_html, weekly_digest_email
from api.schemas.notifications import (
    MarkReadRequest,
    MarkReadResponse,
    NotificationItemResponse,
    NotificationListResponse,
    PushSubscribeRequest,
    PushSubscribeResponse,
    SendNotificationEmailRequest,
    SendNotificationEmailResponse,
    WeeklyDigestDispatchResponse,
)
from api.services.email_service import EmailService
from api.services.push_service import validate_push_subscription

logger = logging.getLogger(__name__)


class NotificationService:
    """Service handling in-app notifications, web push, and transactional email alerts."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.email_service = EmailService(session=db)
        self.identity_repo = IdentityRepository(db)

    # ─────────────────────────────────────────────────────────────────────────
    # 1. In-App Notifications
    # ─────────────────────────────────────────────────────────────────────────

    async def list_user_notifications(
        self,
        principal: AuthenticatedPrincipal,
        limit: int = 20,
    ) -> NotificationListResponse:
        """Fetch notifications for the authenticated user, ordered newest first."""
        stmt = (
            select(Notification)
            .where(Notification.user_id == principal.user_id)
            .order_by(Notification.created_at.desc())
            .limit(limit)
        )
        rows = (await self.db.execute(stmt)).scalars().all()

        unread_stmt = select(func.count(Notification.id)).where(
            Notification.user_id == principal.user_id,
            Notification.read.is_(False),
        )
        unread_count = (await self.db.scalar(unread_stmt)) or 0

        items = [
            NotificationItemResponse(
                id=n.id,
                title=n.title,
                message=n.body,
                type=n.type,
                read=n.read,
                link=n.link,
                created_at=n.created_at,
            )
            for n in rows
        ]

        return NotificationListResponse(items=items, unread_count=unread_count)

    async def mark_notifications_read(
        self,
        principal: AuthenticatedPrincipal,
        payload: MarkReadRequest | None = None,
    ) -> MarkReadResponse:
        """Mark all or specific notifications as read."""
        stmt = update(Notification).where(
            Notification.user_id == principal.user_id,
            Notification.read.is_(False),
        )
        if payload and payload.notification_ids:
            stmt = stmt.where(Notification.id.in_(payload.notification_ids))

        stmt = stmt.values(read=True)
        res = await self.db.execute(stmt)
        await self.db.commit()

        return MarkReadResponse(marked_count=res.rowcount)  # type: ignore[attr-defined]

    async def delete_notification(
        self,
        principal: AuthenticatedPrincipal,
        notification_id: uuid.UUID,
    ) -> None:
        """Delete a single notification owned by the user."""
        stmt = delete(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == principal.user_id,
        )
        res = await self.db.execute(stmt)
        if res.rowcount == 0:  # type: ignore[attr-defined]
            raise NotFoundError("Notification not found.")
        await self.db.commit()

    async def clear_all_notifications(
        self,
        principal: AuthenticatedPrincipal,
    ) -> dict[str, Any]:
        """Delete all notifications for the authenticated user."""
        stmt = delete(Notification).where(Notification.user_id == principal.user_id)
        res = await self.db.execute(stmt)
        await self.db.commit()
        return {"cleared": True, "deleted_count": res.rowcount}  # type: ignore[attr-defined]

    # ─────────────────────────────────────────────────────────────────────────
    # 2. Web Push Subscriptions
    # ─────────────────────────────────────────────────────────────────────────

    async def subscribe_push(
        self,
        principal: AuthenticatedPrincipal,
        payload: PushSubscribeRequest,
    ) -> PushSubscribeResponse:
        """Persist W3C PushSubscription in the user's permanent settings."""
        try:
            subscription = validate_push_subscription(payload.subscription)
        except ValueError as exc:
            raise BadRequestError(str(exc)) from exc

        settings = await self.identity_repo.get_or_create_settings(principal.user_id)
        prefs = (
            dict(settings.custom_preferences)
            if isinstance(settings.custom_preferences, dict)
            else {}
        )
        prefs["push_subscription"] = subscription
        settings.custom_preferences = prefs
        await self.db.commit()
        return PushSubscribeResponse(ok=True)

    async def unsubscribe_push(
        self,
        principal: AuthenticatedPrincipal,
    ) -> PushSubscribeResponse:
        """Remove W3C PushSubscription from the user's settings."""
        settings = await self.identity_repo.get_or_create_settings(principal.user_id)
        prefs = (
            dict(settings.custom_preferences)
            if isinstance(settings.custom_preferences, dict)
            else {}
        )
        prefs.pop("push_subscription", None)
        settings.custom_preferences = prefs
        await self.db.commit()
        return PushSubscribeResponse(ok=True)

    # ─────────────────────────────────────────────────────────────────────────
    # 3. Scheduled Weekly Digest
    # ─────────────────────────────────────────────────────────────────────────

    async def dispatch_weekly_digest(self) -> WeeklyDigestDispatchResponse:
        """Query 7-day learning statistics and dispatch weekly digest emails to subscribers."""
        await set_rls_service_context(self.db, "weekly_digest")
        now = datetime.now(UTC)
        week_start = now - timedelta(days=7)
        week_of = f"{week_start.strftime('%d %b')} - {now.strftime('%d %b %Y')}"

        stmt = (
            select(User, UserProfile, UserSettings)
            .join(UserProfile, UserProfile.user_id == User.id)
            .join(UserSettings, UserSettings.user_id == User.id)
        )
        rows = (await self.db.execute(stmt)).all()

        sent = 0
        failed = 0
        eligible = 0

        for user, profile, settings_row in rows:
            prefs = settings_row.custom_preferences or {}
            if not prefs.get("notificationsDigest", False) or not user.email:
                continue

            eligible += 1
            try:
                msg_stmt = select(func.count(Message.id)).where(
                    Message.user_id == user.id,
                    Message.role == "user",
                    Message.created_at >= week_start,
                )
                messages_count = (await self.db.scalar(msg_stmt)) or 0

                note_stmt = select(func.count(Note.id)).where(
                    Note.user_id == user.id,
                    Note.created_at >= week_start,
                )
                notes_count = (await self.db.scalar(note_stmt)) or 0

                student_name = (
                    profile.display_name
                    if profile and profile.display_name
                    else user.email.split("@")[0]
                )
                subject, html_content, plain_text = weekly_digest_email(
                    student_name=student_name,
                    week_of=week_of,
                    messages_count=messages_count,
                    topics_count=messages_count,
                    quizzes_count=0,
                    notes_count=notes_count,
                    streak=max(1, messages_count // 5) if messages_count >= 5 else 0,
                )

                delivered = await self.email_service.send_email(
                    to=user.email,
                    subject=subject,
                    html_content=html_content,
                    plain_text=plain_text,
                    user_id=user.id,
                )
                # EmailService flushes the delivery log; this workflow owns the
                # transaction and must commit it for the log to survive session close.
                await self.db.commit()
                await set_rls_service_context(self.db, "weekly_digest")
                if delivered:
                    sent += 1
                else:
                    failed += 1
            except Exception as exc:
                await self.db.rollback()
                await set_rls_service_context(self.db, "weekly_digest")
                logger.error("Failed to send weekly digest to user %s: %s", user.id, exc)
                failed += 1

        return WeeklyDigestDispatchResponse(
            ok=True,
            sent=sent,
            failed=failed,
            total_eligible=eligible,
        )

    # ─────────────────────────────────────────────────────────────────────────
    # 4. Targeted Notification Emails
    # ─────────────────────────────────────────────────────────────────────────

    async def send_notification_email(
        self,
        principal: AuthenticatedPrincipal,
        payload: SendNotificationEmailRequest,
    ) -> SendNotificationEmailResponse:
        """Send teacher reply or study reminder email (guarded by role)."""
        user_roles = set(principal.roles)
        if not ({"teacher", "admin"}.intersection(user_roles)):
            raise ForbiddenError("Only teachers and admins can dispatch notification emails.")

        if "teacher" in user_roles and "admin" not in user_roles:
            if payload.escalation_id is None:
                raise ForbiddenError(
                    "Teachers may only message students from assigned escalations."
                )
            allowed_statuses = (
                ("resolved",)
                if payload.type == "teacher_reply"
                else ("in_review", "resolved")
            )
            assigned_escalation = await self.db.scalar(
                select(Escalation.id).where(
                    Escalation.id == payload.escalation_id,
                    Escalation.user_id == payload.target_user_id,
                    Escalation.reviewer_id == principal.user_id,
                    Escalation.status.in_(allowed_statuses),
                )
            )
            if assigned_escalation is None:
                raise ForbiddenError("You are not assigned to this student's escalation.")

        target_user = (
            await self.db.execute(select(User).where(User.id == payload.target_user_id))
        ).scalar_one_or_none()
        if not target_user or not target_user.email:
            raise NotFoundError("Target user not found or has no email.")

        prof_stmt = select(UserProfile).where(UserProfile.user_id == payload.target_user_id)
        target_profile = (await self.db.execute(prof_stmt)).scalar_one_or_none()
        student_name = (
            target_profile.display_name
            if target_profile and target_profile.display_name
            else "Student"
        )

        if payload.type == "teacher_reply":
            teacher_name = payload.payload.get("teacher_name", "Your Teacher")
            thread_title = payload.payload.get("thread_title", "Study Session")
            preview = payload.payload.get("preview_text", "")
            requested_thread_url = str(payload.payload.get("thread_url", "/tutor"))
            thread_url = (
                requested_thread_url
                if re.fullmatch(r"/[A-Za-z0-9/_?&=.%#~-]*", requested_thread_url)
                and not requested_thread_url.startswith("//")
                else "/tutor"
            )

            blockquote_style = (
                "margin:0 0 20px;padding:12px 16px;border-left:3px solid #C96A3D;"
                "background:#f8fafc;border-radius:0 8px 8px 0;font-size:13px;"
                "color:#1e293b;line-height:1.6"
            )
            body = f"""
            <p style="margin:0 0 16px">Hi <strong>{escape_html(student_name)}</strong>,</p>
            <p style="margin:0 0 16px">
              <strong>{escape_html(teacher_name)}</strong> has replied to your question
              "<em>{escape_html(thread_title)}</em>":
            </p>
            <blockquote style="{blockquote_style}">
              {escape_html(preview)}
            </blockquote>
            <p style="margin:0 0 4px;font-size:13px;color:#64748b">
              Log in to continue the conversation and mark it as resolved.
            </p>
            """
            html_content = base_email_template(
                heading="A teacher replied to your question",
                body=body,
                button_text="View Reply →",
                button_url=thread_url,
            )
            subject = f"New reply from {teacher_name}"
            plain_text = f"Teacher {teacher_name} replied to '{thread_title}': {preview}"

        elif payload.type == "study_reminder":
            raw_studied = str(payload.payload.get("last_studied") or "recently")
            last_studied = escape_html(raw_studied)
            body = f"""
            <p style="margin:0 0 16px">Hi <strong>{escape_html(student_name)}</strong>,</p>
            <p style="margin:0 0 16px">
              You haven't studied in a while - your last session was <strong>
              {last_studied}</strong>.
            </p>
            <p style="margin:0 0 20px;font-size:13px;color:#64748b">
              Consistency is the key to exam success. Even 15 minutes today will keep
              the momentum going. Your AI tutor is ready when you are! 🎯
            </p>
            """
            html_content = base_email_template(
                heading="Your studies are waiting! 📚",
                body=body,
                button_text="Continue Studying →",
                button_url="/tutor",
            )
            subject = "Your AI tutor is waiting! 📚"
            plain_text = f"Hi {student_name}, your AI tutor is waiting. Continue studying at /tutor"
        else:
            raise BadRequestError(f"Unsupported notification email type: {payload.type}")

        delivered = await self.email_service.send_email(
            to=target_user.email,
            subject=subject,
            html_content=html_content,
            plain_text=plain_text,
            user_id=target_user.id,
        )
        # Persist the NotificationLog flushed by EmailService before closing the request session.
        await self.db.commit()

        return SendNotificationEmailResponse(
            ok=delivered,
            message=(
                "Email dispatched successfully."
                if delivered
                else "Email delivery failed. Check provider configuration and delivery logs."
            ),
        )
