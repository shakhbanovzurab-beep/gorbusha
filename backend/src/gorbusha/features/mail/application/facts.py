"""What the mail services answer: plain values, never rows (ADR 0100)."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from uuid import UUID


class MailView(StrEnum):
    """A list of the sidebar; `folder` and `label` name theirs by id."""

    INBOX = "inbox"
    IMPORTANT = "important"
    UNREAD = "unread"
    SENT = "sent"
    ARCHIVE = "archive"
    ATTACHMENTS = "attachments"
    SPAM = "spam"
    TRASH = "trash"
    FOLDER = "folder"
    LABEL = "label"
    ALL = "all"


@dataclass(frozen=True, slots=True)
class FolderFacts:
    id: UUID
    name: str
    role: str
    unread: int
    total: int
    leaf: str = ""
    parent_id: UUID | None = None
    icon: str = "folder"
    color: str = "gray"


@dataclass(frozen=True, slots=True)
class LabelFacts:
    id: UUID
    name: str
    color: str
    unread: int
    total: int


@dataclass(frozen=True, slots=True)
class AddressFacts:
    name: str
    address: str


@dataclass(frozen=True, slots=True)
class MessageFacts:
    id: UUID
    folder_id: UUID
    thread_key: str
    subject: str
    from_name: str
    from_address: str
    to: tuple[AddressFacts, ...]
    cc: tuple[AddressFacts, ...]
    sent_at: datetime
    snippet: str
    seen: bool
    starred: bool
    answered: bool
    has_attachments: bool
    labels: tuple[UUID, ...] = ()
    # Писем в цепочке и непрочитанных среди них; 1 — письмо без ответов.
    thread_size: int = 1
    thread_unread: int = 0
    triage: str | None = None
    urgency: str | None = None


@dataclass(frozen=True, slots=True)
class Page:
    items: tuple[MessageFacts, ...]
    next_cursor: str | None


@dataclass(frozen=True, slots=True)
class AttachmentFacts:
    id: UUID
    filename: str
    content_type: str
    size_bytes: int
    # Картинка внутри текста письма: в списке файлов её не показывают.
    inline: bool


@dataclass(frozen=True, slots=True)
class MessageDetail:
    summary: MessageFacts
    folder_role: str
    body_text: str
    html: str | None
    remote_images: int
    attachments: tuple[AttachmentFacts, ...]
    message_id: str | None
    reference_ids: str | None
    # Origins of this message's own inline pictures, so the viewer can allow them without
    # opening the door to arbitrary senders' tracking images.
    inline_origins: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class SearchFilter:
    """What a list or a search keeps; every field is optional and they combine with AND."""

    view: MailView = MailView.INBOX
    folder_id: UUID | None = None
    label_id: UUID | None = None
    query: str | None = None
    sender: str | None = None
    recipient: str | None = None
    subject: str | None = None
    after: datetime | None = None
    before: datetime | None = None
    has_attachments: bool | None = None
    unread: bool | None = None
    important: bool | None = None
    threads: bool = False


@dataclass(frozen=True, slots=True)
class FlagChange:
    """What a change asks of messages; None leaves that flag alone."""

    seen: bool | None = None
    starred: bool | None = None


@dataclass(frozen=True, slots=True)
class SyncResult:
    folders: int
    messages: int
    changed: int
    added_ids: tuple[UUID, ...] = field(default=())
