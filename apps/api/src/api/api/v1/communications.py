import inspect
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.dependencies import get_db
from api.db.models.commerce import OutboxEvent
from api.db.models.communications import ContactMessage, NewsletterSubscriber, Notification
from api.db.models.identity import User, UserRole
from api.db.session import set_rls_service_context
from api.jobs.tasks.outbox_worker import dispatch_outbox_in_background
from api.schemas.communications import (
    ContactSubmitRequest,
    ContactSubmitResponse,
    NewsletterSubscribeRequest,
    NewsletterSubscribeResponse,
    NewsletterUnsubscribeRequest,
    NewsletterUnsubscribeResponse,
)
from api.services.newsletter_service import verify_unsubscribe_token

router = APIRouter(
    prefix="",
    tags=["communications"],
)


@router.post(
    "/contact",
    response_model=ContactSubmitResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a contact inquiry",
)
async def submit_contact_message(
    payload: ContactSubmitRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
) -> Any:
    now = datetime.now(UTC)
    contact_id = uuid.uuid4()

    # 1. Insert into communications.contact_messages
    contact_entry = ContactMessage(
        id=contact_id,
        name=payload.name,
        email=payload.email,
        message=payload.message,
    )
    db.add(contact_entry)

    # 2. Enqueue transactional email outbox event
    outbox = OutboxEvent(
        id=uuid.uuid4(),
        event_type="notification.contact_form_submitted",
        payload={
            "contact_id": str(contact_id),
            "name": payload.name,
            "email": payload.email,
            "subject": payload.subject,
            "category": payload.category,
            "message": payload.message,
        },
        status="pending",
    )
    db.add(outbox)

    # 3. Notify active admins in-app (best-effort)
    try:
        admin_exec = await db.execute(
            select(User.id)
            .join(UserRole, UserRole.user_id == User.id)
            .where(
                UserRole.role_key == "admin",
                UserRole.revoked_at.is_(None),
                User.status == "active",
            )
        )
        scalars_obj = admin_exec.scalars()
        if inspect.iscoroutine(scalars_obj):
            scalars_obj.close()
            admin_rows: list[uuid.UUID] = []
        else:
            raw_rows = scalars_obj.all()
            if inspect.iscoroutine(raw_rows):
                raw_rows.close()
                admin_rows = []
            else:
                admin_rows = list(raw_rows)
        subject_label = payload.subject or payload.category or "General Inquiry"
        if admin_rows:
            await set_rls_service_context(db, "contact_form")
        for admin_id in set(admin_rows):
            db.add(
                Notification(
                    id=uuid.uuid4(),
                    user_id=admin_id,
                    title=f"New Contact Inquiry: {subject_label}",
                    body=f"{payload.name} ({payload.email}): {payload.message[:140]}",
                    type="contact",
                    link="/admin/communications",
                    read=False,
                    created_at=now,
                )
            )
    except Exception:
        pass

    await db.commit()
    background_tasks.add_task(dispatch_outbox_in_background)

    return ContactSubmitResponse(
        id=contact_id,
        message="Thank you for reaching out. We will get back to you shortly.",
        created_at=now,
    )


@router.post(
    "/newsletter/subscribe",
    response_model=NewsletterSubscribeResponse,
    status_code=status.HTTP_200_OK,
    summary="Subscribe to the GilaniAI newsletter",
)
async def subscribe_newsletter(
    payload: NewsletterSubscribeRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
) -> Any:
    normalized_email = payload.email.strip().lower()
    subscriber_id = uuid.uuid4()

    # Insert new subscribers or reactivate an existing unsubscribed address.
    # An already-active address produces no new welcome/outbox event.
    stmt = (
        pg_insert(NewsletterSubscriber)
        .values(
            id=subscriber_id,
            email=normalized_email,
            subscribed=True,
        )
        .on_conflict_do_update(
            index_elements=[NewsletterSubscriber.email],
            set_={"subscribed": True},
            where=NewsletterSubscriber.subscribed.is_(False),
        )
        .returning(
            NewsletterSubscriber.id,
            NewsletterSubscriber.email,
            NewsletterSubscriber.subscribed,
        )
    )
    result = (await db.execute(stmt)).first()
    if result is not None:
        sub_id, email, is_sub = result
        outbox = OutboxEvent(
            id=uuid.uuid4(),
            event_type="notification.newsletter_subscribed",
            payload={"subscriber_id": str(sub_id), "email": email},
            status="pending",
        )
        db.add(outbox)
    else:
        existing = (
            await db.execute(
                select(NewsletterSubscriber).where(NewsletterSubscriber.email == normalized_email)
            )
        ).scalar_one_or_none()
        sub_id = existing.id if existing else subscriber_id
        email = existing.email if existing else normalized_email
        is_sub = bool(existing.subscribed) if existing else True

    await db.commit()
    if result is not None:
        background_tasks.add_task(dispatch_outbox_in_background)

    return NewsletterSubscribeResponse(
        id=sub_id,
        email=email,
        subscribed=is_sub,
        message="Successfully subscribed to the newsletter.",
    )


@router.post(
    "/newsletter/unsubscribe",
    response_model=NewsletterUnsubscribeResponse,
    status_code=status.HTTP_200_OK,
    summary="Unsubscribe from the GilaniAI newsletter",
)
async def unsubscribe_newsletter(
    payload: NewsletterUnsubscribeRequest,
    db: AsyncSession = Depends(get_db),
) -> NewsletterUnsubscribeResponse:
    subscriber_id = verify_unsubscribe_token(payload.token)
    if subscriber_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This unsubscribe link is invalid or has expired.",
        )

    subscriber = (
        await db.execute(
            select(NewsletterSubscriber).where(NewsletterSubscriber.id == subscriber_id)
        )
    ).scalar_one_or_none()

    if subscriber is not None and subscriber.subscribed:
        subscriber.subscribed = False
        await db.commit()

    return NewsletterUnsubscribeResponse()
