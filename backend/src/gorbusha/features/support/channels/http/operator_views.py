"""The operator inbox's response shapes (G7.3)."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from gorbusha.features.support.application.facts import (
    CannedReplyFacts,
    ConversationDetailFacts,
    ConversationFacts,
    ConversationPage,
    MessageFacts,
    TicketFacts,
)
from gorbusha.features.support.channels.http.views import SupportAttachmentOut, attachment_out

OPERATOR_ID = "admin"
OPERATOR_NAME = "Поддержка Gorbusha"


class SupportTeammateOut(BaseModel):
    id: str
    name: str
    avatar_url: str | None


class SupportLastMessageOut(BaseModel):
    author: str
    kind: str
    body: str
    created_at: datetime


class SupportUserSummaryOut(BaseModel):
    id: UUID
    name: str
    email: str
    avatar_url: str | None


class SupportUserProfileOut(SupportUserSummaryOut):
    plan: str
    app_version: str
    os: str
    signed_up_at: datetime
    recent_errors: int


class SupportMessageOut(BaseModel):
    id: UUID
    author: str
    kind: str
    author_name: str | None
    body: str
    attachments: list[SupportAttachmentOut]
    created_at: datetime
    read_at: datetime | None


class SupportConversationOut(BaseModel):
    id: UUID
    number: int
    subject: str
    user: SupportUserSummaryOut
    channel: str
    status: str
    priority: str
    assignee: SupportTeammateOut | None
    unread_count: int
    last_message: SupportLastMessageOut
    created_at: datetime
    updated_at: datetime


class PastSupportConversationOut(BaseModel):
    id: UUID
    number: int
    subject: str
    status: str
    updated_at: datetime


class SupportConversationDetailOut(SupportConversationOut):
    messages: list[SupportMessageOut]
    profile: SupportUserProfileOut
    past_conversations: list[PastSupportConversationOut]


class SupportConversationsOut(BaseModel):
    conversations: list[SupportConversationOut]
    counts: dict[str, int]
    me: SupportTeammateOut
    teammates: list[SupportTeammateOut]


class SupportCannedReplyOut(BaseModel):
    id: UUID
    title: str
    body: str


class SupportCannedRepliesOut(BaseModel):
    replies: list[SupportCannedReplyOut]


def operator() -> SupportTeammateOut:
    return SupportTeammateOut(id=OPERATOR_ID, name=OPERATOR_NAME, avatar_url=None)


def conversation_out(row: ConversationFacts) -> SupportConversationOut:
    return SupportConversationOut(
        id=row.id,
        number=row.number,
        subject=row.subject,
        user=SupportUserSummaryOut(
            id=row.user_id, name=row.user_name, email=row.user_email, avatar_url=None
        ),
        channel=row.channel,
        status=row.status,
        priority=row.priority,
        assignee=operator() if row.assignee == OPERATOR_ID else None,
        unread_count=row.unread_count,
        last_message=SupportLastMessageOut(
            author=row.last_author, kind="reply", body=row.last_message, created_at=row.updated_at
        ),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def conversations_out(page: ConversationPage) -> SupportConversationsOut:
    me = operator()
    return SupportConversationsOut(
        conversations=[conversation_out(row) for row in page.items],
        counts=page.counts,
        me=me,
        teammates=[me],
    )


def message_out(row: MessageFacts) -> SupportMessageOut:
    return SupportMessageOut(
        id=row.id,
        author=row.author,
        kind=row.kind,
        author_name=row.author_name,
        body=row.body,
        attachments=[attachment_out(item) for item in row.attachments],
        created_at=row.created_at,
        read_at=None,
    )


def detail_out(row: ConversationDetailFacts) -> SupportConversationDetailOut:
    conversation = conversation_out(row.conversation)
    return SupportConversationDetailOut(
        **conversation.model_dump(),
        messages=[message_out(message) for message in row.messages],
        profile=SupportUserProfileOut(
            id=row.conversation.user_id,
            name=row.conversation.user_name,
            email=row.conversation.user_email,
            avatar_url=None,
            plan=row.conversation.user_plan,
            app_version="—",
            os="—",
            signed_up_at=row.conversation.created_at,
            recent_errors=0,
        ),
        past_conversations=[_past(ticket) for ticket in row.past],
    )


def canned_out(rows: tuple[CannedReplyFacts, ...]) -> SupportCannedRepliesOut:
    return SupportCannedRepliesOut(
        replies=[SupportCannedReplyOut(id=row.id, title=row.title, body=row.body) for row in rows]
    )


def _past(row: TicketFacts) -> PastSupportConversationOut:
    status = "resolved" if row.status == "resolved" else "open"
    return PastSupportConversationOut(
        id=row.id, number=row.number, subject=row.subject, status=status, updated_at=row.updated_at
    )
