"""Reading the account's mirror: folders, labels, pages, conversations and one message."""

from collections.abc import Sequence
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
    AddressFacts,
    AttachmentFacts,
    FolderFacts,
    LabelFacts,
    MessageDetail,
    MessageFacts,
    Page,
    SearchFilter,
)
from gorbusha.features.mail.application.queries import (
    HIDDEN_ROLES,
    encode_cursor,
    listing,
    page_of,
    thread_counts,
)
from gorbusha.features.mail.domain.html import sanitize
from gorbusha.features.mail.domain.parsing import referenced_cids
from gorbusha.features.mail.infrastructure.client_records import Label, MessageLabel
from gorbusha.features.mail.infrastructure.message_records import Attachment, Folder, Message
from gorbusha.features.mail.infrastructure.reading_records import Reading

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
            items = await self._facts(session, org_id, rows, threads=wanted.threads)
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
            return tuple([await self._detail(session, org_id, row, role) for row, role in pairs])

    async def message(self, org_id: UUID, message_id: UUID) -> MessageDetail:
        """One message ready to show."""
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            row = await _message(session, org_id, message_id)
            role = await session.scalar(select(Folder.role).where(Folder.id == row.folder_id))
            return await self._detail(session, org_id, row, role or "other")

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

    async def _detail(
        self, session: AsyncSession, org_id: UUID, row: Message, role: str
    ) -> MessageDetail:
        files = list(
            await session.scalars(
                select(Attachment)
                .where(Attachment.message_id == row.id, Attachment.org_id == org_id)
                .order_by(Attachment.filename)
            )
        )
        shown = referenced_cids(row.body_html)
        links: dict[str, str] = {}
        for item in files:
            if item.content_id and item.content_id in shown:
                link = await self._objects.presign_get(
                    item.object_key,
                    filename=item.filename,
                    disposition=Disposition.INLINE,
                    content_type=item.content_type,
                )
                links[item.content_id] = link.url
        safe = sanitize(row.body_html, links) if row.body_html else None
        [summary] = await self._facts(session, org_id, [row], threads=False)
        return MessageDetail(
            summary=summary,
            folder_role=role,
            body_text=row.body_text,
            html=None if safe is None else safe.html,
            remote_images=0 if safe is None else safe.remote_images,
            attachments=tuple(
                AttachmentFacts(
                    item.id,
                    item.filename,
                    item.content_type,
                    item.size_bytes,
                    inline=bool(item.content_id and item.content_id in shown),
                )
                for item in files
            ),
            message_id=row.message_id,
            reference_ids=row.reference_ids,
        )

    async def _facts(
        self, session: AsyncSession, org_id: UUID, rows: Sequence[Message], *, threads: bool
    ) -> tuple[MessageFacts, ...]:
        ids = [row.id for row in rows]
        labels: dict[UUID, list[UUID]] = {}
        for message_id, label_id in await session.execute(
            select(MessageLabel.message_id, MessageLabel.label_id).where(
                MessageLabel.message_id.in_(ids)
            )
        ):
            labels.setdefault(message_id, []).append(label_id)
        readings = {
            reading.message_id: reading
            for reading in await session.scalars(select(Reading).where(Reading.message_id.in_(ids)))
        }
        sizes: dict[str, tuple[int, int]] = {}
        if threads and rows:
            keys = list({row.thread_key for row in rows})
            for key, total, unread in await session.execute(thread_counts(org_id, keys)):
                sizes[key] = (total, unread)
        return tuple(
            facts_of(row, labels.get(row.id, ()), readings.get(row.id), sizes.get(row.thread_key))
            for row in rows
        )


def facts_of(
    row: Message,
    labels: Sequence[UUID],
    reading: Reading | None,
    size: tuple[int, int] | None,
) -> MessageFacts:
    """A message's list facts with its labels, Leo's verdict and its conversation's size."""
    triage = None
    if reading is not None and reading.status == "ready":
        triage = reading.user_triage or reading.triage
    total, unread = size or (1, 0 if row.seen else 1)
    return MessageFacts(
        id=row.id,
        folder_id=row.folder_id,
        thread_key=row.thread_key,
        subject=row.subject,
        from_name=row.from_name,
        from_address=row.from_address,
        to=tuple(
            AddressFacts(a.get("name", ""), a.get("address", "")) for a in row.to_addresses or ()
        ),
        cc=tuple(
            AddressFacts(a.get("name", ""), a.get("address", "")) for a in row.cc_addresses or ()
        ),
        sent_at=row.sent_at,
        snippet=row.snippet,
        seen=row.seen,
        starred=row.starred,
        answered=row.answered,
        has_attachments=row.has_attachments,
        labels=tuple(labels),
        thread_size=total,
        thread_unread=unread,
        triage=triage,
        urgency=None if reading is None else reading.urgency,
    )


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
