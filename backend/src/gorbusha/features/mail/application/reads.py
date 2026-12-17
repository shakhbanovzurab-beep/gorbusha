"""Reading the account's mirror: folders, labels, pages, conversations and one message."""

from http import HTTPStatus
from typing import Final
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.storage.port import Disposition, ObjectStorage
from gorbusha.features.mail.application.facts import (
    FolderFacts,
    LabelFacts,
    MessageDetail,
    Page,
    SearchFilter,
)
from gorbusha.features.mail.application.message_details import details, facts_many
from gorbusha.features.mail.application.queries import (
    HIDDEN_ROLES,
    encode_cursor,
    listing,
    page_of,
)
from gorbusha.features.mail.infrastructure.client_records import Label, MessageLabel
from gorbusha.features.mail.infrastructure.message_records import Attachment, Folder, Message

THREAD_MAX: Final = 50


class MailReads:
    """Answers the cabinet's and Leo's reads of one account's mail."""

    def __init__(self, transactions: Transactions, objects: ObjectStorage) -> None:
        self._transactions = transactions
        self._objects = objects

    async def folders(self, org_id: UUID) -> tuple[FolderFacts, ...]:
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            rows = list(
                await session.scalars(
                    select(Folder).where(Folder.org_id == org_id).order_by(Folder.role, Folder.name)
                )
            )
        return tuple(folder_facts(row) for row in rows)

    async def labels(self, org_id: UUID) -> tuple[LabelFacts, ...]:
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            rows = await session.execute(
                select(
                    Label,
                    func.count(Message.id),
                    func.count(Message.id).filter(~Message.seen),
                )
                .outerjoin(MessageLabel, MessageLabel.label_id == Label.id)
                .outerjoin(Message, Message.id == MessageLabel.message_id)
                .where(Label.org_id == org_id)
                .group_by(Label.id)
                .order_by(func.lower(Label.name))
            )
            return tuple(
                LabelFacts(label.id, label.name, label.color, unread, total)
                for label, total, unread in rows
            )

    async def page(
        self, org_id: UUID, wanted: SearchFilter, cursor: str | None, limit: int
    ) -> Page:
        """One page of a view or a search, newest first."""
        limit = max(1, min(limit, 100))
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            rows = list(await session.scalars(page_of(listing(org_id, wanted), cursor, limit)))
            more = len(rows) > limit
            rows = rows[:limit]
            items = await facts_many(session, org_id, rows, threads=wanted.threads)
        last = rows[-1] if more and rows else None
        return Page(items, None if last is None else encode_cursor(last.sent_at, last.id))

    async def counts(self, org_id: UUID) -> dict[str, int]:
        """The sidebar's badges: unread messages, important ones, and those with files."""
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            row = (
                await session.execute(
                    select(
                        func.count().filter(~Message.seen),
                        func.count().filter(Message.starred),
                        func.count().filter(Message.starred & ~Message.seen),
                    )
                    .join(Folder, Folder.id == Message.folder_id)
                    .where(
                        Message.org_id == org_id,
                        ~Message.deleted,
                        Folder.role.not_in(HIDDEN_ROLES),
                    )
                )
            ).one()
        return {"unread": row[0], "important": row[1], "important_unread": row[2]}

    async def thread(self, org_id: UUID, message_id: UUID) -> tuple[MessageDetail, ...]:
        """The conversation of a message, oldest first, each message ready to show."""
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            anchor = await _message(session, org_id, message_id)
            role = await session.scalar(select(Folder.role).where(Folder.id == anchor.folder_id))
            statement = (
                select(Message, Folder.role)
                .join(Folder, Folder.id == Message.folder_id)
                .where(Message.org_id == org_id, Message.thread_key == anchor.thread_key)
            )
            if role not in HIDDEN_ROLES:
                statement = statement.where(Folder.role.not_in(HIDDEN_ROLES))
            found = await session.execute(
                statement.order_by(Message.sent_at.desc()).limit(THREAD_MAX)
            )
            pairs = sorted(found, key=lambda pair: pair[0].sent_at)
            return await details(session, org_id, self._objects, pairs)

    async def message(self, org_id: UUID, message_id: UUID) -> MessageDetail:
        """One message ready to show."""
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            row = await _message(session, org_id, message_id)
            role = await session.scalar(select(Folder.role).where(Folder.id == row.folder_id))
            [detail] = await details(session, org_id, self._objects, [(row, role or "other")])
            return detail

    async def attachment(
        self, org_id: UUID, attachment_id: UUID, *, inline: bool
    ) -> tuple[str, str, str]:
        """A short-lived link to a file of a message, its name and type."""
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            row = await session.scalar(
                select(Attachment).where(
                    Attachment.id == attachment_id, Attachment.org_id == org_id
                )
            )
        if row is None:
            raise AppError("attachment_not_found", HTTPStatus.NOT_FOUND)
        link = await self._objects.presign_get(
            row.object_key,
            filename=row.filename,
            disposition=Disposition.INLINE if inline else Disposition.ATTACHMENT,
            content_type=row.content_type,
        )
        return link.url, row.filename, row.content_type


async def _message(session: AsyncSession, org_id: UUID, message_id: UUID) -> Message:
    row = await session.scalar(
        select(Message).where(Message.id == message_id, Message.org_id == org_id)
    )
    if row is None:
        raise AppError("message_not_found", HTTPStatus.NOT_FOUND)
    return row


def folder_facts(row: Folder) -> FolderFacts:
    """A stored folder as the API shows it: the full path, its last part and its looks."""
    leaf = row.name.rsplit(row.separator, 1)[-1] if row.role == "other" else row.name
    return FolderFacts(
        row.id, row.name, row.role, row.unread, row.total, leaf, row.parent_id, row.icon, row.color
    )
