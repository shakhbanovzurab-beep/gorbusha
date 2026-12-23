"""What the support routes return, independent of the storage records (G7.2-G7.3)."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from gorbusha.features.support.domain.tickets import Author, MessageKind


@dataclass(frozen=True, slots=True)
class AttachmentFacts:
    """One file of a message; the URL is a short-lived download link."""

    name: str
    size_bytes: int
    content_type: str
    url: str | None


@dataclass(frozen=True, slots=True)
class MessageFacts:
    """One message or internal note in a ticket thread."""

    id: UUID
    author: Author
    author_name: str | None
    kind: MessageKind
    event: str | None
    body: str
    attachments: tuple[AttachmentFacts, ...]
    created_at: datetime


@dataclass(frozen=True, slots=True)
class TicketFacts:
    """A ticket row in the person's list."""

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


@dataclass(frozen=True, slots=True)
class TicketDetailFacts:
    """A ticket with its thread."""

    ticket: TicketFacts
    messages: tuple[MessageFacts, ...]


@dataclass(frozen=True, slots=True)
class ConversationFacts:
    """A ticket as the operator inbox shows it."""

    id: UUID
    number: int
    subject: str
    user_id: UUID
    user_name: str
    user_email: str
    user_plan: str
    channel: str
    status: str
    priority: str
    assignee: str | None
    unread_count: int
    last_message: str
    last_author: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class ConversationDetailFacts:
    """The operator's detail: the ticket, its notes and the user's earlier tickets."""

    conversation: ConversationFacts
    messages: tuple[MessageFacts, ...]
    past: tuple[TicketFacts, ...]


@dataclass(frozen=True, slots=True)
class ConversationPage:
    """The operator list with per-status counts."""

    items: tuple[ConversationFacts, ...]
    counts: dict[str, int]


@dataclass(frozen=True, slots=True)
class CannedReplyFacts:
    """A saved operator answer."""

    id: UUID
    title: str
    body: str


@dataclass(frozen=True, slots=True)
class IncomingFile:
    """A file the API read from a multipart body, before it is stored."""

    name: str
    content_type: str
    body: bytes


@dataclass(frozen=True, slots=True)
class TicketDraft:
    """A new ticket as the form sends it."""

    subject: str
    category: str
    body: str
    files: tuple[IncomingFile, ...] = ()


@dataclass(frozen=True, slots=True)
class ReplyDraft:
    """A reply as the composer sends it."""

    body: str
    files: tuple[IncomingFile, ...] = ()


@dataclass(frozen=True, slots=True)
class TicketUpdate:
    """What the person may change on their ticket."""

    status: str | None = None
    rating: str | None = None
    unread: bool | None = None
