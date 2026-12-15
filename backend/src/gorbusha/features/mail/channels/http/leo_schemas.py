"""The mail API's shapes of Leo's answers (ADR 0100)."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from gorbusha.features.mail.application.leo_waiting import ReadingFacts, WaitingItem
from gorbusha.features.mail.channels.http.schemas import MailMessageOut, MailStrict, message_out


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


def reading_out(facts: ReadingFacts) -> MailReadingOut:
    return MailReadingOut(**{name: getattr(facts, name) for name in MailReadingOut.model_fields})


def waiting_out(item: WaitingItem) -> MailWaitingOut:
    return MailWaitingOut(
        message=message_out(item.message), reading=reading_out(item.reading), outgoing=item.outgoing
    )
