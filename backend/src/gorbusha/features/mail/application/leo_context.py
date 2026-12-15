"""What Leo reads about a message besides its text: the thread, the sender and the owner."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Final
from uuid import UUID

from sqlalchemy import Text, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.mail.domain.text import cut, without_quotes
from gorbusha.features.mail.domain.triage_rules import Addressed, Signals
from gorbusha.features.mail.infrastructure.message_records import Attachment, Folder, Message
from gorbusha.features.mail.infrastructure.reading_records import SenderFeedback
from gorbusha.features.mail.infrastructure.records import Mailbox

THREAD_MESSAGES: Final = 6
THREAD_TEXT: Final = 1_500
BODY_TEXT: Final = 8_000
HISTORY: Final = timedelta(days=365)


@dataclass(frozen=True, slots=True)
class MessageContext:
    """A message with everything its reading needs."""

    message: Message
    role: str
    owner_id: UUID
    address: str
    signals: Signals
    thread: tuple[Message, ...]
    attachments: tuple[str, ...]
    sender_messages: int


async def message_context(session: AsyncSession, org_id: UUID, message_id: UUID) -> MessageContext:
    """The message, its earlier thread and the facts about its sender, in one transaction."""
    found = (
        await session.execute(
            select(Message, Folder.role)
            .join(Folder, Folder.id == Message.folder_id)
            .where(Message.id == message_id, Message.org_id == org_id)
        )
    ).first()
    mailbox = await session.scalar(select(Mailbox).where(Mailbox.org_id == org_id))
    if found is None or mailbox is None:
        raise AppError("message_not_found", HTTPStatus.NOT_FOUND)
    message, role = found
    address = mailbox.address.lower()
    sender = message.from_address.lower()
    from_sender, replied = await _sender_history(session, org_id, sender)
    feedback = await session.get(SenderFeedback, (org_id, sender))
    signals = Signals(
        bulk=message.bulk,
        addressed=_addressed(message, address),
        owner_replied_before=replied,
        dismissed_before=0 if feedback is None else feedback.dismissed,
        confirmed_before=0 if feedback is None else feedback.confirmed,
        answered=message.answered,
        outgoing=role == "sent" or sender == address,
    )
    thread = await _earlier(session, org_id, message)
    files = await _files(session, message.id)
    return MessageContext(
        message, role, mailbox.created_by, mailbox.address, signals, thread, files, from_sender
    )


async def _sender_history(session: AsyncSession, org_id: UUID, sender: str) -> tuple[int, int]:
    """How many emails the sender wrote in a year, and how many the owner wrote to them."""
    since = datetime.now(UTC) - HISTORY
    from_sender = await session.scalar(
        select(func.count()).where(
            Message.org_id == org_id,
            func.lower(Message.from_address) == sender,
            Message.sent_at >= since,
        )
    )
    replied = await session.scalar(
        select(func.count())
        .select_from(Message)
        .join(Folder, Folder.id == Message.folder_id)
        .where(
            Message.org_id == org_id,
            Folder.role == "sent",
            func.lower(cast(Message.to_addresses, Text)).contains(sender),
            Message.sent_at >= since,
        )
    )
    return int(from_sender or 0), int(replied or 0)


async def _earlier(session: AsyncSession, org_id: UUID, message: Message) -> tuple[Message, ...]:
    """The conversation's messages before this one, oldest first."""
    rows = await session.scalars(
        select(Message)
        .where(
            Message.org_id == org_id,
            Message.thread_key == message.thread_key,
            Message.id != message.id,
            Message.sent_at <= message.sent_at,
        )
        .order_by(Message.sent_at.desc())
        .limit(THREAD_MESSAGES)
    )
    return tuple(reversed(list(rows)))


async def _files(session: AsyncSession, message_id: UUID) -> tuple[str, ...]:
    """The names and types of the message's files, not its inline pictures."""
    rows = await session.execute(
        select(Attachment.filename, Attachment.content_type).where(
            Attachment.message_id == message_id, Attachment.content_id.is_(None)
        )
    )
    return tuple(f"{name} ({kind})" for name, kind in rows)


def thread_text(context: MessageContext) -> str:
    """The earlier messages, each without its quoted history."""
    if not context.thread:
        return "(none)"
    parts = [
        f"--- {item.from_name} <{item.from_address}>, {item.sent_at:%Y-%m-%d %H:%M} UTC\n"
        f"{cut(without_quotes(item.body_text), THREAD_TEXT)}"
        for item in context.thread
    ]
    return "\n".join(parts)


def email_text(message: Message) -> str:
    """The message's headers and its new text."""
    to = ", ".join(item.get("address", "") for item in message.to_addresses or ())
    cc = ", ".join(item.get("address", "") for item in message.cc_addresses or ())
    return (
        f"From: {message.from_name} <{message.from_address}>\nTo: {to}\nCc: {cc}\n"
        f"Date: {message.sent_at:%Y-%m-%d %H:%M} UTC\nSubject: {message.subject}\n\n"
        f"{cut(without_quotes(message.body_text) or message.body_text, BODY_TEXT)}"
    )


def _addressed(message: Message, address: str) -> Addressed:
    to = {item.get("address", "").lower() for item in message.to_addresses or ()}
    cc = {item.get("address", "").lower() for item in message.cc_addresses or ()}
    if address in to:
        return Addressed.TO
    if address in cc:
        return Addressed.CC
    return Addressed.HIDDEN
