"""The support lifecycle: statuses, categories, priorities, author kinds and events (G7.1)."""

from enum import StrEnum
from typing import Final

MAX_SUBJECT: Final = 120
MAX_BODY: Final = 5000
MAX_ATTACHMENTS: Final = 5
MAX_ATTACHMENT_BYTES: Final = 10 * 1024 * 1024


class TicketStatus(StrEnum):
    """Where a ticket waits: on support, on the person, or closed."""

    OPEN = "open"
    AWAITING_YOU = "awaiting_you"
    RESOLVED = "resolved"


class Category(StrEnum):
    """The topic the person chose."""

    BILLING = "billing"
    BUG = "bug"
    ACCOUNT = "account"
    FEATURE = "feature"
    OTHER = "other"


class Priority(StrEnum):
    """How urgent the operator made the ticket."""

    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


class Author(StrEnum):
    """Who wrote a message; `system` is an event in the thread."""

    YOU = "you"
    SUPPORT = "support"
    SYSTEM = "system"


class MessageKind(StrEnum):
    """A reply both sides see or an operator's internal note."""

    REPLY = "reply"
    NOTE = "note"


class Event(StrEnum):
    """What a system message records."""

    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"
    REOPENED = "reopened"
    ASSIGNED = "assigned"


class Rating(StrEnum):
    """The person's verdict on a resolved ticket."""

    GOOD = "good"
    BAD = "bad"


ADMIN_STATUS: Final = {
    "open": TicketStatus.OPEN,
    "pending": TicketStatus.AWAITING_YOU,
    "resolved": TicketStatus.RESOLVED,
}
USER_STATUS: Final = {
    TicketStatus.OPEN: "open",
    TicketStatus.AWAITING_YOU: "pending",
    TicketStatus.RESOLVED: "resolved",
}


def opened_status() -> TicketStatus:
    """A new ticket waits on support."""
    return TicketStatus.OPEN


def replied_status() -> TicketStatus:
    """A person's reply always puts the ticket back on support, reopening it when closed."""
    return TicketStatus.OPEN


def operator_status(value: str) -> TicketStatus:
    """The admin panel's `pending` is the user's `awaiting_you`."""
    try:
        return ADMIN_STATUS[value]
    except KeyError as error:
        raise ValueError(value) from error
