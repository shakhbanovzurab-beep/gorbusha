"""The support routes' response shapes (G7.2)."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from gorbusha.features.support.application.facts import (
    AttachmentFacts,
    MessageFacts,
    TicketDetailFacts,
    TicketFacts,
)


class SupportAttachmentOut(BaseModel):
    name: str
    size_bytes: int
    content_type: str
    url: str | None


class SupportTicketMessageOut(BaseModel):
    id: UUID
    author: str
    author_name: str | None
    event: str | None
    body: str
    attachments: list[SupportAttachmentOut]
    created_at: datetime


class SupportTicketOut(BaseModel):
    id: UUID
    number: int
    subject: str
    category: str
    status: str
    unread: bool
    rating: str | None
    last_message: str
    created_at: datetime
    updated_at: datetime


class SupportTicketDetailOut(SupportTicketOut):
    messages: list[SupportTicketMessageOut]


class SupportTicketsPageOut(BaseModel):
    items: list[SupportTicketOut]
    next_cursor: str | None


def attachment_out(row: AttachmentFacts) -> SupportAttachmentOut:
    return SupportAttachmentOut(
        name=row.name,
        size_bytes=row.size_bytes,
        content_type=row.content_type,
        url=row.url,
    )


def message_out(row: MessageFacts) -> SupportTicketMessageOut:
    return SupportTicketMessageOut(
        id=row.id,
        author=row.author,
        author_name=row.author_name,
        event=row.event,
        body=row.body,
        attachments=[attachment_out(item) for item in row.attachments],
        created_at=row.created_at,
    )


def ticket_out(row: TicketFacts) -> SupportTicketOut:
    return SupportTicketOut(
        id=row.id,
        number=row.number,
        subject=row.subject,
        category=row.category,
        status=row.status,
        unread=row.unread,
        rating=row.rating,
        last_message=row.last_message,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def detail_out(row: TicketDetailFacts) -> SupportTicketDetailOut:
    ticket = ticket_out(row.ticket)
    return SupportTicketDetailOut(
        **ticket.model_dump(),
        messages=[message_out(message) for message in row.messages],
    )
