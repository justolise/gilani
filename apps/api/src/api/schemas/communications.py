import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class ContactSubmitRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    email: str = Field(..., pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=320)
    subject: str | None = Field(default=None, max_length=200)
    category: str = Field(
        default="general",
        pattern=r"^(general|bug|billing|account|curriculum|partnership|press|other)$",
    )
    message: str = Field(..., min_length=1, max_length=5000)


class ContactSubmitResponse(BaseModel):
    id: uuid.UUID
    message: str = "Thank you for reaching out. We will get back to you shortly."
    created_at: datetime


class NewsletterSubscribeRequest(BaseModel):
    email: str = Field(..., pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=320)


class NewsletterSubscribeResponse(BaseModel):
    id: uuid.UUID
    email: str
    subscribed: bool
    message: str = "Successfully subscribed to the newsletter."
