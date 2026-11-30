"""What the complaint routes return, independent of storage rows (moderation plan)."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal
from uuid import UUID


@dataclass(frozen=True, slots=True)
class IncomingFile:
    """A file read from a multipart body, before it is stored."""

    name: str
    content_type: str
    body: bytes


@dataclass(frozen=True, slots=True)
class ComplaintDraft:
    """A new complaint as the form sends it."""

    target_type: str
    target_id: UUID
    reason: str
    description: str
    files: tuple[IncomingFile, ...] = ()


@dataclass(frozen=True, slots=True)
class AttachmentFacts:
    """One evidence file with a short-lived download link."""

    id: UUID
    name: str
    size_bytes: int
    content_type: str
    url: str | None


@dataclass(frozen=True, slots=True)
class EventFacts:
    """One step of the processing history."""

    id: UUID
    kind: str
    body: str
    internal: bool
    actor_name: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class ComplaintFacts:
    """A complaint as the person's and the admin's lists show it."""

    id: UUID
    reference: str
    number: int
    home: str
    account_id: UUID
    submitted_by: UUID
    reporter_name: str
    reporter_email: str
    target_type: str
    target_id: UUID
    target_name: str
    reason: str
    description: str
    status: str
    resolution: str
    attachments: tuple[AttachmentFacts, ...] = ()
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)


@dataclass(frozen=True, slots=True)
class ComplaintDetailFacts:
    """One complaint with its evidence and history."""

    complaint: ComplaintFacts
    events: tuple[EventFacts, ...]
    target_status: str | None = None
    target_owner_id: UUID | None = None
    target_history: tuple[ComplaintFacts, ...] = ()


@dataclass(frozen=True, slots=True)
class ComplaintPage:
    """The admin list with per-status counts."""

    items: tuple[ComplaintFacts, ...]
    counts: dict[str, int]


@dataclass(frozen=True, slots=True)
class AdminQuery:
    """The admin list's filters."""

    status: str = "all"
    target_type: str | None = None
    query: str | None = None
    limit: int = 100


@dataclass(frozen=True, slots=True)
class StatusChange:
    """The status and the resolution an admin sets."""

    status: str
    resolution: str | None = None


@dataclass(frozen=True, slots=True)
class HistoryEntry:
    """An internal note, a request for information or a warning."""

    kind: Literal["comment", "request_info", "warning"]
    body: str


@dataclass(frozen=True, slots=True)
class Sanction:
    """A temporary restriction, a block or its reversal."""

    kind: Literal["restrict", "block", "unblock"]
    reason: str
