"""A ticket's thread: its rows, its system events and the facts both sides read."""

from collections.abc import Mapping, Sequence
from datetime import datetime
from http import HTTPStatus
from uuid import UUID

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.features.support.application.facts import AttachmentFacts, MessageFacts, TicketFacts
from gorbusha.features.support.domain.tickets import MAX_BODY, Author, Event, MessageKind
from gorbusha.features.support.infrastructure.records import Attachment, Message, Ticket


def not_found() -> AppError:
    """The ticket does not exist for whoever asks."""
    return AppError("ticket_not_found", HTTPStatus.NOT_FOUND)


def checked_body(value: str, code: str) -> str:
    """The trimmed text of a message; an empty or overlong one is refused with the code."""
    text = value.strip()
    if not 1 <= len(text) <= MAX_BODY:
        raise AppError(code, HTTPStatus.UNPROCESSABLE_ENTITY)
    return text


def person_message(ticket: Ticket, user_id: UUID, body: str, now: datetime) -> Message:
    """The person's own message in the thread."""
    return Message(
        id=new_id(),
        ticket_id=ticket.id,
        account_id=ticket.account_id,
        author=Author.YOU.value,
        author_user_id=user_id,
        author_name=None,
        kind=MessageKind.REPLY.value,
        body=body,
        created_at=now,
    )


def system_message(ticket: Ticket, event: Event, now: datetime) -> Message:
    """An event of the ticket, shown in its thread."""
    return Message(
        id=new_id(),
        ticket_id=ticket.id,
        account_id=ticket.account_id,
        author=Author.SYSTEM.value,
        author_user_id=None,
        author_name=None,
        kind=MessageKind.REPLY.value,
        event=event.value,
        body="",
        created_at=now,
    )


def message_facts(
    message: Message,
    attachments: Sequence[Attachment],
    urls: Mapping[UUID, str],
) -> MessageFacts:
    """A stored message with its files, as both sides' screens read it."""
    return MessageFacts(
        id=message.id,
        author=Author(message.author),
        author_name=message.author_name,
        kind=MessageKind(message.kind),
        event=message.event,
        body=message.body,
        attachments=tuple(
            AttachmentFacts(
                name=row.name,
                size_bytes=row.size_bytes,
                content_type=row.content_type,
                url=urls.get(row.id),
            )
            for row in attachments
        ),
        created_at=message.created_at,
    )


def ticket_facts(row: Ticket) -> TicketFacts:
    """The ticket as a list shows it."""
    return TicketFacts(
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
