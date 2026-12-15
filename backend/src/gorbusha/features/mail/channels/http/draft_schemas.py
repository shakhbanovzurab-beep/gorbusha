"""The mail API's draft shapes (ADR 0100)."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from gorbusha.features.mail.application.drafts import DraftFacts, DraftFile
from gorbusha.features.mail.channels.http.schemas import Email, MailStrict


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
