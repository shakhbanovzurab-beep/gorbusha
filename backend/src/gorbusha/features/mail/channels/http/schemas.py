"""The mail API's public shapes (ADR 0100)."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from gorbusha.features.mail.application.contacts import ContactFacts
from gorbusha.features.mail.application.facts import (
    AttachmentFacts,
    FolderFacts,
    LabelFacts,
    MessageDetail,
    MessageFacts,
)

Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    ),
]
Color = Literal["gray", "red", "orange", "yellow", "green", "teal", "blue", "violet", "pink"]
FolderIcon = Literal[
    "folder",
    "briefcase",
    "star",
    "heart",
    "flag",
    "bookmark",
    "receipt",
    "truck",
    "package",
    "users",
    "tag",
    "archive",
]


class MailStrict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MailFolderOut(BaseModel):
    id: UUID
    name: str
    leaf: str
    role: str
    unread: int
    total: int
    parent_id: UUID | None
    icon: str
    color: str


class MailLabelOut(BaseModel):
    id: UUID
    name: str
    color: str
    unread: int
    total: int


class MailAddressOut(BaseModel):
    name: str
    address: str


class MailMessageOut(BaseModel):
    id: UUID
    folder_id: UUID
    thread_key: str
    subject: str
    from_name: str
    from_address: str
    to: list[MailAddressOut]
    cc: list[MailAddressOut]
    sent_at: datetime
    snippet: str
    seen: bool
    starred: bool
    answered: bool
    has_attachments: bool
    labels: list[UUID]
    thread_size: int
    thread_unread: int
    triage: str | None
    urgency: str | None


class MailPageOut(BaseModel):
    items: list[MailMessageOut]
    next_cursor: str | None


class MailAttachmentOut(BaseModel):
    id: UUID
    filename: str
    content_type: str
    size_bytes: int
    inline: bool


class MailMessageDetailOut(MailMessageOut):
    folder_role: str
    body_text: str
    html: str | None
    remote_images: int
    attachments: list[MailAttachmentOut]
    inline_origins: list[str]


class MailCountsOut(BaseModel):
    unread: int
    important: int
    important_unread: int
    waiting: int
    drafts: int


class MailFlagsBody(MailStrict):
    ids: list[UUID] = Field(min_length=1, max_length=500)
    seen: bool | None = None
    starred: bool | None = None


class MailIdsBody(MailStrict):
    ids: list[UUID] = Field(min_length=1, max_length=500)


class MailMoveBody(MailIdsBody):
    folder_id: UUID


class MailLabelChangeBody(MailIdsBody):
    on: bool


class MailCountOut(BaseModel):
    changed: int


class MailSyncOut(BaseModel):
    folders: int
    messages: int
    changed: int


class MailLinkOut(BaseModel):
    url: str
    filename: str
    content_type: str


class MailLabelBody(MailStrict):
    name: str = Field(min_length=1, max_length=60)
    color: Color = "gray"


class MailLabelEditBody(MailStrict):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    color: Color | None = None


class MailFolderBody(MailStrict):
    name: str = Field(min_length=1, max_length=100)
    icon: FolderIcon = "folder"
    color: Color = "gray"
    parent_id: UUID | None = None


class MailFolderEditBody(MailStrict):
    """What changes; `parent_id` moves the folder, and null moves it to the top level."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    icon: FolderIcon | None = None
    color: Color | None = None
    parent_id: UUID | None = None


class MailContactOut(BaseModel):
    address: str
    name: str
    messages: int
    last_at: datetime


def contact_out(facts: ContactFacts) -> MailContactOut:
    return MailContactOut(
        address=facts.address, name=facts.name, messages=facts.messages, last_at=facts.last_at
    )


def folder_out(facts: FolderFacts) -> MailFolderOut:
    return MailFolderOut(
        id=facts.id,
        name=facts.name,
        leaf=facts.leaf or facts.name,
        role=facts.role,
        unread=facts.unread,
        total=facts.total,
        parent_id=facts.parent_id,
        icon=facts.icon,
        color=facts.color,
    )


def label_out(facts: LabelFacts) -> MailLabelOut:
    return MailLabelOut(
        id=facts.id, name=facts.name, color=facts.color, unread=facts.unread, total=facts.total
    )


def message_out(facts: MessageFacts) -> MailMessageOut:
    return MailMessageOut(
        id=facts.id,
        folder_id=facts.folder_id,
        thread_key=facts.thread_key,
        subject=facts.subject,
        from_name=facts.from_name,
        from_address=facts.from_address,
        to=[MailAddressOut(name=a.name, address=a.address) for a in facts.to],
        cc=[MailAddressOut(name=a.name, address=a.address) for a in facts.cc],
        sent_at=facts.sent_at,
        snippet=facts.snippet,
        seen=facts.seen,
        starred=facts.starred,
        answered=facts.answered,
        has_attachments=facts.has_attachments,
        labels=list(facts.labels),
        thread_size=facts.thread_size,
        thread_unread=facts.thread_unread,
        triage=facts.triage,
        urgency=facts.urgency,
    )


def attachment_out(facts: AttachmentFacts) -> MailAttachmentOut:
    return MailAttachmentOut(
        id=facts.id,
        filename=facts.filename,
        content_type=facts.content_type,
        size_bytes=facts.size_bytes,
        inline=facts.inline,
    )


def detail_out(detail: MessageDetail) -> MailMessageDetailOut:
    return MailMessageDetailOut(
        **message_out(detail.summary).model_dump(),
        folder_role=detail.folder_role,
        body_text=detail.body_text,
        html=detail.html,
        remote_images=detail.remote_images,
        attachments=[attachment_out(item) for item in detail.attachments],
        inline_origins=list(detail.inline_origins),
    )
