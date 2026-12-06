import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, status
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.dependencies import get_db
from api.db.models.commerce import OutboxEvent
from api.db.models.communications import ContactMessage, NewsletterSubscriber
from api.schemas.communications import (
    ContactSubmitRequest,
    ContactSubmitResponse,
    NewsletterSubscribeRequest,
    NewsletterSubscribeResponse,
)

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

    await db.commit()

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
    db: AsyncSession = Depends(get_db),
) -> Any:
    subscriber_id = uuid.uuid4()

    # Upsert subscriber: if exists and unsubscribed, re-subscribe
    stmt = (
        pg_insert(NewsletterSubscriber)
        .values(
            id=subscriber_id,
            email=payload.email,
            subscribed=True,
        )
        .on_conflict_do_update(
            index_elements=[NewsletterSubscriber.email],
            set_={"subscribed": True},
        )
        .returning(
            NewsletterSubscriber.id,
            NewsletterSubscriber.email,
            NewsletterSubscriber.subscribed,
        )
    )
    result = (await db.execute(stmt)).first()
    sub_id, email, is_sub = result if result else (subscriber_id, payload.email, True)

    # Outbox event
    outbox = OutboxEvent(
        id=uuid.uuid4(),
        event_type="notification.newsletter_subscribed",
        payload={"subscriber_id": str(sub_id), "email": email},
        status="pending",
    )
    db.add(outbox)

    await db.commit()

    return NewsletterSubscribeResponse(
        id=sub_id,
        email=email,
        subscribed=is_sub,
        message="Successfully subscribed to the newsletter.",
    )
