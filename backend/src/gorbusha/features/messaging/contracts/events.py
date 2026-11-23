"""The messaging facts other slices may subscribe to (G4.2)."""

from datetime import datetime
from typing import ClassVar
from uuid import UUID

from gorbusha.core.events.domain_event import DomainEvent, EventCode


class MessageSent(DomainEvent):
    """A message was appended to a conversation."""

    event_type: ClassVar[str] = "messaging.message.sent"
    version: ClassVar[int] = 1

    message_id: UUID
    conversation_id: UUID
    store_org_id: UUID
    supplier_org_id: UUID
    sender_org_id: UUID
    sender_user_id: UUID
    seq: int
    kind: EventCode
    sent_at: datetime


class MessageRead(DomainEvent):
    """A person read a conversation up to a sequence number."""

    event_type: ClassVar[str] = "messaging.message.read"
    version: ClassVar[int] = 1

    conversation_id: UUID
    store_org_id: UUID
    supplier_org_id: UUID
    reader_org_id: UUID
    reader_user_id: UUID
    seq: int


class ConversationBlocked(DomainEvent):
    """One account blocked the other in a conversation."""

    event_type: ClassVar[str] = "messaging.conversation.blocked"
    version: ClassVar[int] = 1

    conversation_id: UUID
    store_org_id: UUID
    supplier_org_id: UUID
    blocker_org_id: UUID


MESSAGING_EVENTS: tuple[type[DomainEvent], ...] = (
    MessageSent,
    MessageRead,
    ConversationBlocked,
)
