"""The mail API's public shapes (ADR 0100)."""

from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from gorbusha.features.mail.application.drafts import DraftFacts, DraftFile
from gorbusha.features.mail.application.facts import (
    AttachmentFacts,
    FolderFacts,
    LabelFacts,
    MessageDetail,
    MessageFacts,
)
from gorbusha.features.mail.application.leo_waiting import ReadingFacts, WaitingItem

Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    ),
]
Color = Literal["gray", "red", "orange", "yellow", "green", "teal", "blue", "violet", "pink"]


class MailStrict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MailFolderOut(BaseModel):
    id: UUID
    name: str
    role: str
    unread: int
    total: int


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


class MailDraftBody(MailStrict):
    mode: Literal["new", "reply", "reply_all", "forward"] = "new"
    source_message_id: UUID | None = None
    to: list[Email] = Field(default_factory=list, max_length=50)
    cc: list[Email] = Field(default_factory=list, max_length=50)
    bcc: list[Email] = Field(default_factory=list, max_length=50)
    subject: str = Field(default="", max_length=1000)
    html: str = Field(default="", max_length=2_000_000)
    text: str = Field(default="", max_length=1_000_000)


class MailDraftSaveBody(MailDraftBody):
    version: int = Field(ge=1)


class MailDraftFileOut(BaseModel):
    id: UUID
    filename: str
    content_type: str
    size_bytes: int
    inline: bool


class MailDraftOut(BaseModel):
    id: UUID
    mode: str
    source_message_id: UUID | None
    to: list[str]
    cc: list[str]
    bcc: list[str]
    subject: str
    html: str
    text: str
    version: int
    updated_at: datetime
    files: list[MailDraftFileOut]


class MailAttachBody(MailStrict):
    upload_id: UUID
    inline: bool = False


class MailSentOut(BaseModel):
    status: Literal["sent"]
    message_id: str


class MailReadingOut(BaseModel):
    message_id: UUID
    status: str
    source: str | None
    triage: str | None
    leo_triage: str | None
    urgency: str | None
    reason: str
    action: str
    consequence: str
    summary: str
    reply_by: datetime | None
    details: dict[str, Any]
    error: str | None
    done_at: datetime | None
    snoozed_until: datetime | None


class MailWaitingOut(BaseModel):
    message: MailMessageOut
    reading: MailReadingOut
    outgoing: bool


class MailAttentionBody(MailStrict):
    action: Literal["done", "undo", "snooze", "dismiss", "confirm"]
    until: datetime | None = None


class MailReplyBody(MailStrict):
    mode: Literal[
        "my_style", "short", "detailed", "formal", "friendly", "business", "softer", "confident"
    ]
    language: str | None = Field(default=None, min_length=2, max_length=12)


class MailRewriteBody(MailStrict):
    text: str = Field(min_length=1, max_length=20_000)
    task: Literal[
        "rephrase",
        "fix",
        "structure",
        "formal",
        "friendly",
        "business",
        "softer",
        "confident",
        "shorter",
        "longer",
        "translate",
    ]
    language: str | None = Field(default=None, min_length=2, max_length=12)


class MailTextOut(BaseModel):
    text: str


class MailAskBody(MailStrict):
    question: str = Field(min_length=2, max_length=500)


class MailAnswerOut(BaseModel):
    answer: str
    sources: list[str]


def folder_out(facts: FolderFacts) -> MailFolderOut:
    return MailFolderOut(
        id=facts.id, name=facts.name, role=facts.role, unread=facts.unread, total=facts.total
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
    )


def file_out(item: DraftFile) -> MailDraftFileOut:
    return MailDraftFileOut(
        id=item.id,
        filename=item.filename,
        content_type=item.content_type,
        size_bytes=item.size_bytes,
        inline=item.inline,
    )


def draft_out(facts: DraftFacts) -> MailDraftOut:
    content = facts.content
    return MailDraftOut(
        id=facts.id,
        mode=content.mode,
        source_message_id=content.source_message_id,
        to=list(content.to),
        cc=list(content.cc),
        bcc=list(content.bcc),
        subject=content.subject,
        html=content.html,
        text=content.text,
        version=facts.version,
        updated_at=facts.updated_at,
        files=[file_out(item) for item in facts.files],
    )


def reading_out(facts: ReadingFacts) -> MailReadingOut:
    return MailReadingOut(**{name: getattr(facts, name) for name in MailReadingOut.model_fields})


def waiting_out(item: WaitingItem) -> MailWaitingOut:
    return MailWaitingOut(
        message=message_out(item.message), reading=reading_out(item.reading), outgoing=item.outgoing
    )
