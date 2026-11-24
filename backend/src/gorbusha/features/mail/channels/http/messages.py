"""The account's mailbox routes: folders, messages, attachments, sync and send (G8.12)."""

from datetime import datetime
from http import HTTPStatus
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.mail.application.insights import MailInsight, MailInsightSummary
from gorbusha.features.mail.application.mail import (
    AddressFacts,
    FlagChange,
    FolderFacts,
    Mail,
    MessageDetail,
    MessageFacts,
    SendRequest,
    SyncResult,
)
from gorbusha.features.mail.channels.http.access import MailAccess, require_mail

Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    ),
]


class MailFolderOut(BaseModel):
    id: UUID
    name: str
    role: str
    unread: int
    total: int


class MailAddressOut(BaseModel):
    name: str
    address: str


class MailMessageOut(BaseModel):
    id: UUID
    folder_id: UUID
    subject: str
    from_name: str
    from_address: str
    to: list[MailAddressOut]
    cc: list[MailAddressOut]
    sent_at: datetime
    snippet: str
    seen: bool
    starred: bool
    has_attachments: bool


class MailAttachmentOut(BaseModel):
    id: UUID
    filename: str
    content_type: str
    size_bytes: int


class MailMessageDetailOut(MailMessageOut):
    body_text: str
    body_html: str | None
    attachments: list[MailAttachmentOut]


class MailFlagsBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    seen: bool | None = None
    starred: bool | None = None
    deleted: bool | None = None


class MailSendBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    to: list[Email] = Field(min_length=1, max_length=50)
    cc: list[Email] = Field(default_factory=list, max_length=50)
    subject: str = Field(min_length=1, max_length=1000)
    text: str = Field(min_length=1, max_length=200_000)
    html: str | None = Field(default=None, max_length=200_000)
    attachment_file_ids: list[UUID] = Field(default_factory=list, max_length=20)


class MailSyncOut(BaseModel):
    folders: int
    messages: int


class MailAttachmentLinkOut(BaseModel):
    url: str
    filename: str
    content_type: str


class MailInsightOut(BaseModel):
    summary: str
    key_points: list[str]
    next_step: str | None
    reply_by: datetime | None
    waiting: bool
    priority: str
    labels: list[str]
    draft: str | None


class MailInsightSummaryOut(BaseModel):
    message_id: UUID
    summary: str
    key_points: list[str]
    next_step: str | None
    reply_by: datetime | None
    waiting: bool
    priority: str
    draft: str | None


class MoveBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    folder_id: UUID


class MailSendAnswer(BaseModel):
    """The message was handed to the mail server."""

    status: Literal["sent"]


def folder_out(facts: FolderFacts) -> MailFolderOut:
    return MailFolderOut(
        id=facts.id,
        name=facts.name,
        role=facts.role,
        unread=facts.unread,
        total=facts.total,
    )


def address_out(facts: AddressFacts) -> MailAddressOut:
    return MailAddressOut(name=facts.name, address=facts.address)


def message_out(facts: MessageFacts) -> MailMessageOut:
    return MailMessageOut(
        id=facts.id,
        folder_id=facts.folder_id,
        subject=facts.subject,
        from_name=facts.from_name,
        from_address=facts.from_address,
        to=[address_out(item) for item in facts.to],
        cc=[address_out(item) for item in facts.cc],
        sent_at=facts.sent_at,
        snippet=facts.snippet,
        seen=facts.seen,
        starred=facts.starred,
        has_attachments=facts.has_attachments,
    )


def detail_out(detail: MessageDetail) -> MailMessageDetailOut:
    return MailMessageDetailOut(
        **message_out(detail.summary).model_dump(),
        body_text=detail.body_text,
        body_html=detail.body_html,
        attachments=[
            MailAttachmentOut(
                id=item.id,
                filename=item.filename,
                content_type=item.content_type,
                size_bytes=item.size_bytes,
            )
            for item in detail.attachments
        ],
    )


def insight_summary_out(facts: MailInsightSummary) -> MailInsightSummaryOut:
    return MailInsightSummaryOut(
        message_id=facts.message_id,  # type: ignore[arg-type]
        summary=facts.summary,
        key_points=list(facts.key_points),
        next_step=facts.next_step,
        reply_by=facts.reply_by,
        waiting=facts.waiting,
        priority=facts.priority,
        draft=facts.draft,
    )


def insight_out(facts: MailInsight) -> MailInsightOut:
    return MailInsightOut(
        summary=facts.summary,
        key_points=list(facts.key_points),
        next_step=facts.next_step,
        reply_by=facts.reply_by,
        waiting=facts.waiting,
        priority=facts.priority,
        labels=list(facts.labels),
        draft=facts.draft,
    )


def _insight_routes(router: APIRouter, mail: Mail, access: object) -> None:
    @router.get("/insights")
    async def list_insights(
        who: Annotated[MailAccess, Depends(access)], folder_id: UUID | None = None
    ) -> list[MailInsightSummaryOut]:
        rows = await mail.insights(who.home, who.account_id, folder_id)
        return [insight_summary_out(row) for row in rows]

    @router.get("/messages/{message_id}/insight")
    async def read_insight(
        who: Annotated[MailAccess, Depends(access)], message_id: UUID
    ) -> MailInsightOut:
        return insight_out(await mail.insight(who.home, who.account_id, message_id))

    @router.post("/messages/{message_id}/move")
    async def move_message(
        who: Annotated[MailAccess, Depends(access)], message_id: UUID, body: MoveBody
    ) -> MailMessageOut:
        return message_out(await mail.move(who.home, who.account_id, message_id, body.folder_id))


def build_mail_router(
    mail: Mail, transactions: HomeTransactions, ports: PortDirectory
) -> APIRouter:
    """The account's mailbox routes."""
    router = APIRouter(prefix="/v1/mail", tags=["mail"])
    access = require_mail(transactions, ports)
    _insight_routes(router, mail, access)

    @router.get("/folders")
    async def list_folders(who: Annotated[MailAccess, Depends(access)]) -> list[MailFolderOut]:
        return [folder_out(item) for item in await mail.folders(who.home, who.account_id)]

    @router.post("/sync", status_code=HTTPStatus.OK)
    async def sync(who: Annotated[MailAccess, Depends(access)]) -> MailSyncOut:
        result: SyncResult = await mail.sync(who.home, who.account_id)
        return MailSyncOut(folders=result.folders, messages=result.messages)

    @router.get("/messages")
    async def list_messages(
        who: Annotated[MailAccess, Depends(access)],
        folder_id: UUID | None = None,
        q: Annotated[str | None, Query(max_length=200)] = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 50,
    ) -> list[MailMessageOut]:
        rows = await mail.messages(
            who.home, who.account_id, folder_id=folder_id, query=q, limit=limit
        )
        return [message_out(row) for row in rows]

    @router.get("/messages/{message_id}")
    async def read_message(
        who: Annotated[MailAccess, Depends(access)], message_id: UUID
    ) -> MailMessageDetailOut:
        return detail_out(await mail.message(who.home, who.account_id, message_id))

    @router.patch("/messages/{message_id}")
    async def change_message(
        who: Annotated[MailAccess, Depends(access)], message_id: UUID, body: MailFlagsBody
    ) -> MailMessageOut:
        facts = await mail.set_flags(
            who.home,
            who.account_id,
            message_id,
            FlagChange(seen=body.seen, starred=body.starred, deleted=body.deleted),
        )
        return message_out(facts)

    @router.get("/attachments/{attachment_id}")
    async def download_attachment(
        who: Annotated[MailAccess, Depends(access)], attachment_id: UUID
    ) -> MailAttachmentLinkOut:
        url, filename, content_type, _key = await mail.attachment(
            who.home, who.account_id, attachment_id
        )
        return MailAttachmentLinkOut(url=url, filename=filename, content_type=content_type)

    @router.post("/send", status_code=HTTPStatus.ACCEPTED)
    async def send_message(
        who: Annotated[MailAccess, Depends(access)], body: MailSendBody
    ) -> MailSendAnswer:
        await mail.send(
            who.home,
            who.account_id,
            who.user_id,
            SendRequest(
                to=tuple(body.to),
                cc=tuple(body.cc),
                subject=body.subject,
                text=body.text,
                html=body.html,
                file_ids=tuple(body.attachment_file_ids),
            ),
        )
        return MailSendAnswer(status="sent")

    return router
