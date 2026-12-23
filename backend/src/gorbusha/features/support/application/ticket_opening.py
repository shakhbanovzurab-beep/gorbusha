"""The first rows of a ticket: who opened it, what they wrote and the acknowledgement (G7.2)."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import ACCOUNT_PROFILE_READER
from gorbusha.features.support.application.attachments import StoredFile, attach
from gorbusha.features.support.application.thread import person_message, system_message
from gorbusha.features.support.domain.tickets import Author, Event, opened_status
from gorbusha.features.support.infrastructure.records import Ticket
from gorbusha.features.workspaces.contracts import ACCOUNT_READER


@dataclass(frozen=True, slots=True)
class Opening:
    """A checked ticket whose files already lie in the storage."""

    ticket_id: UUID
    account_id: UUID
    user_id: UUID
    category: str
    subject: str
    body: str
    stored: tuple[StoredFile, ...]


async def open_ticket(session: AsyncSession, ports: PortDirectory, opening: Opening) -> Ticket:
    """Write the ticket with its first message and the acknowledgement event."""
    account = await ports.get(ACCOUNT_READER).account(session, opening.account_id)
    profile = await ports.get(ACCOUNT_PROFILE_READER).profile(session, opening.user_id)
    number = await session.scalar(select(func.nextval("support_ticket_number_seq")))
    now = datetime.now(UTC)
    ticket = Ticket(
        id=opening.ticket_id,
        account_id=opening.account_id,
        account_name="Аккаунт" if account is None else account.name,
        account_email="" if profile is None or profile.email is None else profile.email,
        account_plan="free",
        channel="web",
        opened_by=opening.user_id,
        number=int(str(number)),
        subject=opening.subject,
        category=opening.category,
        status=opened_status(),
        unread=False,
        operator_unread=1,
        last_message=opening.body[:200],
        last_author=Author.YOU.value,
        last_message_at=now,
        created_at=now,
        updated_at=now,
    )
    session.add(ticket)
    await session.flush()
    message = person_message(ticket, opening.user_id, opening.body, now + timedelta(microseconds=1))
    session.add(message)
    await session.flush()
    attach(session, ticket, message, opening.stored)
    session.add(system_message(ticket, Event.ACKNOWLEDGED, now + timedelta(microseconds=2)))
    return ticket
