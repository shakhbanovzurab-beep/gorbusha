"""The mailbox's reading and changing routes (ADR 0100)."""

from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.mail.application.contacts import ContactOrder
from gorbusha.features.mail.application.facts import FlagChange, MailView, SearchFilter
from gorbusha.features.mail.application.services import MailServices
from gorbusha.features.mail.channels.http.access import MailAccess, require_mail
from gorbusha.features.mail.channels.http.schemas import (
    MailContactOut,
    MailCountOut,
    MailCountsOut,
    MailFlagsBody,
    MailFolderOut,
    MailIdsBody,
    MailLabelChangeBody,
    MailLabelOut,
    MailLinkOut,
    MailMessageDetailOut,
    MailMoveBody,
    MailPageOut,
    MailSyncOut,
    contact_out,
    detail_out,
    folder_out,
    label_out,
    message_out,
)

type Access = Callable[..., Awaitable[MailAccess]]


class MessageQuery(BaseModel):
    """A list or a search: one view and any filters, which combine."""

    model_config = ConfigDict(extra="forbid")

    view: MailView = MailView.INBOX
    folder_id: UUID | None = None
    label_id: UUID | None = None
    q: str | None = Field(default=None, max_length=200)
    sender: str | None = Field(default=None, max_length=200)
    recipient: str | None = Field(default=None, max_length=200)
    subject: str | None = Field(default=None, max_length=200)
    after: datetime | None = None
    before: datetime | None = None
    has_attachments: bool | None = None
    unread: bool | None = None
    important: bool | None = None
    threads: bool = False
    cursor: str | None = Field(default=None, max_length=200)
    limit: int = Field(default=50, ge=1, le=100)

    def wanted(self) -> SearchFilter:
        return SearchFilter(
            view=self.view,
            folder_id=self.folder_id,
            label_id=self.label_id,
            query=self.q,
            sender=self.sender,
            recipient=self.recipient,
            subject=self.subject,
            after=self.after,
            before=self.before,
            has_attachments=self.has_attachments,
            unread=self.unread,
            important=self.important,
            threads=self.threads,
        )


def build_mail_router(
    mail: MailServices, transactions: Transactions, ports: PortDirectory
) -> APIRouter:
    """The account's mailbox routes."""
    router = APIRouter(prefix="/v1/mail", tags=["mail"])
    access = require_mail(transactions, ports)
    _reads(router, mail, access)
    _changes(router, mail, access)
    return router


def _reads(router: APIRouter, mail: MailServices, access: Access) -> None:
    @router.get("/folders")
    async def list_folders(who: Annotated[MailAccess, Depends(access)]) -> list[MailFolderOut]:
        """The mailbox's folders with their unread and total counts."""
        return [folder_out(item) for item in await mail.reads.folders(who.account_id)]

    @router.get("/labels")
    async def list_labels(who: Annotated[MailAccess, Depends(access)]) -> list[MailLabelOut]:
        """The account's labels with their counts."""
        return [label_out(item) for item in await mail.reads.labels(who.account_id)]

    @router.get("/contacts")
    async def list_contacts(
        who: Annotated[MailAccess, Depends(access)],
        q: Annotated[str, Query(max_length=200)] = "",
        order: ContactOrder = ContactOrder.RECENT,
    ) -> list[MailContactOut]:
        """Everyone the account has written with, recent first or by name."""
        found = await mail.contacts.contacts(who.account_id, q, order)
        return [contact_out(item) for item in found]

    @router.get("/counts")
    async def read_counts(who: Annotated[MailAccess, Depends(access)]) -> MailCountsOut:
        """The sidebar's badges."""
        counts = await mail.reads.counts(who.account_id)
        waiting = await mail.waiting.count(who.account_id)
        drafts = len(await mail.drafts.listed(who.account_id, who.user_id))
        return MailCountsOut(**counts, waiting=waiting, drafts=drafts)

    @router.get("/messages")
    async def list_messages(
        who: Annotated[MailAccess, Depends(access)],
        query: Annotated[MessageQuery, Query()],
    ) -> MailPageOut:
        """A page of a view or a search, newest first."""
        page = await mail.reads.page(who.account_id, query.wanted(), query.cursor, query.limit)
        items = [message_out(item) for item in page.items]
        return MailPageOut(items=items, next_cursor=page.next_cursor)

    @router.get("/messages/{message_id}")
    async def read_message(
        who: Annotated[MailAccess, Depends(access)], message_id: UUID
    ) -> MailMessageDetailOut:
        """One message ready to show: sanitised HTML, text and files."""
        return detail_out(await mail.reads.message(who.account_id, message_id))

    @router.get("/messages/{message_id}/thread")
    async def read_thread(
        who: Annotated[MailAccess, Depends(access)], message_id: UUID
    ) -> list[MailMessageDetailOut]:
        """The message's conversation, oldest first."""
        return [detail_out(item) for item in await mail.reads.thread(who.account_id, message_id)]

    @router.get("/attachments/{attachment_id}")
    async def attachment_link(
        who: Annotated[MailAccess, Depends(access)],
        attachment_id: UUID,
        *,
        inline: bool = False,
    ) -> MailLinkOut:
        """A short-lived link to download or preview a file of a message."""
        url, filename, content_type = await mail.reads.attachment(
            who.account_id, attachment_id, inline=inline
        )
        return MailLinkOut(url=url, filename=filename, content_type=content_type)


def _changes(router: APIRouter, mail: MailServices, access: Access) -> None:
    @router.post("/sync")
    async def sync(who: Annotated[MailAccess, Depends(access)]) -> MailSyncOut:
        """Bring the mirror up to the server now."""
        result = await mail.sync.sync(who.account_id)
        return MailSyncOut(folders=result.folders, messages=result.messages, changed=result.changed)

    @router.post("/messages/flags")
    async def change_flags(
        who: Annotated[MailAccess, Depends(access)], body: MailFlagsBody
    ) -> MailCountOut:
        """Mark messages read or unread, important or not."""
        change = FlagChange(body.seen, body.starred)
        return MailCountOut(changed=await mail.changes.flag(who.account_id, body.ids, change))

    @router.post("/messages/move")
    async def move_messages(
        who: Annotated[MailAccess, Depends(access)], body: MailMoveBody
    ) -> MailCountOut:
        """Move messages to a folder."""
        return MailCountOut(
            changed=await mail.changes.move(who.account_id, body.ids, body.folder_id)
        )

    @router.post("/messages/delete")
    async def delete_messages(
        who: Annotated[MailAccess, Depends(access)], body: MailIdsBody
    ) -> MailCountOut:
        """Move messages to the trash; in the trash, delete them for good."""
        return MailCountOut(changed=await mail.changes.remove(who.account_id, body.ids))

    @router.post("/messages/labels/{label_id}")
    async def label_messages(
        who: Annotated[MailAccess, Depends(access)],
        label_id: UUID,
        body: MailLabelChangeBody,
    ) -> MailCountOut:
        """Put a label on messages or take it off."""
        changed = await mail.changes.label(who.account_id, body.ids, label_id, on=body.on)
        return MailCountOut(changed=changed)

    @router.post("/folders/{folder_id}/read")
    async def read_folder(
        who: Annotated[MailAccess, Depends(access)], folder_id: UUID
    ) -> MailCountOut:
        """Mark every message of a folder read."""
        return MailCountOut(changed=await mail.changes.read_all(who.account_id, folder_id))
