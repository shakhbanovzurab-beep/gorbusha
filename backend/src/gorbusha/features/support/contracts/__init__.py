"""The support facts other slices may subscribe to (G7.2)."""

from typing import ClassVar
from uuid import UUID

from gorbusha.core.events.domain_event import DomainEvent, EventCode


class SupportReplied(DomainEvent):
    """A message was added to a ticket; `author` is `you` or `support`."""

    event_type: ClassVar[str] = "support.ticket.replied"
    version: ClassVar[int] = 1

    ticket_id: UUID
    account_id: UUID
    number: int
    author: EventCode
    opened_by: UUID | None = None


class SupportResolved(DomainEvent):
    """A ticket moved to resolved, by its person or by the operator."""

    event_type: ClassVar[str] = "support.ticket.resolved"
    version: ClassVar[int] = 1

    ticket_id: UUID
    account_id: UUID
    number: int


SUPPORT_EVENTS: tuple[type[DomainEvent], ...] = (SupportReplied, SupportResolved)
