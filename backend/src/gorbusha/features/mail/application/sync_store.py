"""What one sync pass writes: folders, new messages with their files, flags and expunges."""

import asyncio
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from typing import Final
from uuid import UUID

import structlog
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.storage.port import ObjectStorage
from gorbusha.features.mail.application.sync_rows import (
    FlagWindow,
    FolderCursor,
    StoredFolder,
    attachment_key,
    attachment_row,
    message_row,
)
from gorbusha.features.mail.domain.parsing import parse_message
from gorbusha.features.mail.infrastructure.imap_replies import RemoteFolder, RemoteMessage
from gorbusha.features.mail.infrastructure.message_records import Attachment, Folder, Message
from gorbusha.features.mail.infrastructure.reading_records import Reading

log = structlog.stdlib.get_logger(__name__)
# Leo читает входящие и отправленные: во вторых — обещания самого человека.
READ_ROLES = frozenset({"inbox", "sent"})
DELETE_BATCH: Final = 1000

__all__ = ["FlagWindow", "FolderCursor", "StoredFolder", "SyncStore", "attachment_key"]


class SyncStore:
    """Writes one account's mirror in short transactions."""

    def __init__(self, transactions: Transactions, objects: ObjectStorage) -> None:
        self._transactions = transactions
        self._objects = objects

    async def folders(
        self, org_id: UUID, remote: Sequence[RemoteFolder]
    ) -> dict[str, StoredFolder]:
        """Upsert the listed folders, drop the ones the server no longer has."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            rows = {
                row.remote_name: row
                for row in await session.scalars(select(Folder).where(Folder.org_id == org_id))
            }
            taken: set[str] = set()
            for item in remote:
                role = item.role if item.role == "other" or item.role not in taken else "other"
                taken.add(role)
                row = rows.get(item.remote_name)
                if row is None:
                    row = Folder(
                        id=new_id(),
                        org_id=org_id,
                        name=item.name[:200],
                        remote_name=item.remote_name,
                        role=role,
                    )
                    session.add(row)
                    rows[item.remote_name] = row
                else:
                    row.name, row.role = item.name[:200], role
                row.separator = item.separator
            _nest(rows, remote)
            listed = {item.remote_name for item in remote}
            gone = [row.id for name, row in rows.items() if name not in listed]
            if listed and gone:
                await session.execute(delete(Folder).where(Folder.id.in_(gone)))
            await session.flush()
            return {
                name: StoredFolder(row.id, name, row.role, row.uid_validity, row.last_uid)
                for name, row in rows.items()
                if name in listed
            }

    async def reset(self, org_id: UUID, folder_id: UUID, uid_validity: int | None) -> None:
        """The server renumbered the folder: forget its messages and start again."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            keys = list(
                await session.scalars(
                    select(Attachment.object_key)
                    .join(Message, Message.id == Attachment.message_id)
                    .where(Message.folder_id == folder_id)
                )
            )
            await session.execute(delete(Message).where(Message.folder_id == folder_id))
            await session.execute(
                update(Folder)
                .where(Folder.id == folder_id)
                .values(uid_validity=uid_validity, last_uid=0)
            )
        if keys:
            await self._objects.delete_many(keys)

    async def flag_window(self, org_id: UUID, folder_id: UUID, size: int) -> int:
        """The smallest UID among the folder's newest `size` messages; 0 for an empty one."""
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            newest = (
                select(Message.uid)
                .where(Message.folder_id == folder_id)
                .order_by(Message.uid.desc())
                .limit(size)
                .subquery()
            )
            found = await session.scalar(select(func.min(newest.c.uid)))
        return int(found or 0)

    async def add(
        self, org_id: UUID, folder: StoredFolder, fetched: Iterable[RemoteMessage]
    ) -> tuple[int, list[UUID]]:
        """Store fetched messages not yet stored: how many, and the ones Leo should read."""
        stored = 0
        to_read: list[UUID] = []
        for remote in fetched:
            message_id = await self._add_one(org_id, folder, remote)
            if message_id is None:
                continue
            stored += 1
            if folder.role in READ_ROLES:
                to_read.append(message_id)
        return stored, to_read

    async def _add_one(
        self, org_id: UUID, folder: StoredFolder, remote: RemoteMessage
    ) -> UUID | None:
        if not await self._absent(org_id, folder.id, remote.uid):
            return None
        parsed = await asyncio.to_thread(parse_message, remote.raw)
        message_id = new_id()
        files = [
            (item, attachment_key(org_id, message_id, item.id, item.filename))
            for item in parsed.attachments
        ]
        uploaded: list[str] = []
        try:
            for item, key in files:
                await self._objects.put(key, item.content, content_type=item.content_type)
                uploaded.append(key)
            lowered = {flag.lower() for flag in remote.flags}
            async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
                session.add(message_row(org_id, folder.id, remote, message_id, parsed, lowered))
                for item, key in files:
                    session.add(attachment_row(org_id, message_id, item, key))
                if folder.role in READ_ROLES:
                    session.add(Reading(message_id=message_id, org_id=org_id, status="pending"))
                await session.flush()
            return message_id
        except IntegrityError:
            await self._discard(uploaded)
            return None
        except BaseException:
            await self._discard(uploaded)
            raise

    async def _absent(self, org_id: UUID, folder_id: UUID, uid: int) -> bool:
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            existing = await session.scalar(
                select(Message.id).where(Message.folder_id == folder_id, Message.uid == uid)
            )
        return existing is None

    async def _discard(self, keys: list[str]) -> None:
        if not keys:
            return
        try:
            await self._objects.delete_many(keys)
        except Exception:  # noqa: BLE001 — a failed cleanup must not hide the original outcome
            log.warning("Объекты вложений письма не удалены после сбоя", count=len(keys))

    async def reconcile(self, org_id: UUID, folder_id: UUID, window: FlagWindow) -> int:
        """Apply the server's flags; drop the messages it expunged. How many rows changed."""
        changed = 0
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            rows = await session.execute(
                select(
                    Message.id,
                    Message.uid,
                    Message.seen,
                    Message.starred,
                    Message.answered,
                ).where(Message.folder_id == folder_id, Message.uid >= window.first_uid)
            )
            gone: list[UUID] = []
            now = datetime.now(UTC)
            for message_id, uid, seen, starred, answered in rows:
                flags = window.flags.get(uid)
                if flags is None:
                    if window.uid_next is None or uid < window.uid_next:
                        gone.append(message_id)
                    continue
                lowered = {flag.lower() for flag in flags}
                state = ("\\seen" in lowered, "\\flagged" in lowered, "\\answered" in lowered)
                if state != (seen, starred, answered):
                    await session.execute(
                        update(Message)
                        .where(Message.id == message_id, Message.org_id == org_id)
                        .values(
                            seen=state[0],
                            starred=state[1],
                            answered=state[2],
                            updated_at=now,
                        )
                    )
                    changed += 1
            for start in range(0, len(gone), DELETE_BATCH):
                await session.execute(
                    delete(Message).where(Message.id.in_(gone[start : start + DELETE_BATCH]))
                )
        return changed + len(gone)

    async def settle(self, org_id: UUID, folder_id: UUID, cursor: FolderCursor) -> None:
        """The folder's cursor and counts after a pass: the cursor never stays below a UID
        the server already listed, so a message the pass skipped is not fetched forever."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            await refresh_counts(session, org_id, folder_id)
            await session.execute(
                update(Folder)
                .where(Folder.id == folder_id)
                .values(
                    uid_validity=cursor.uid_validity,
                    uid_next=cursor.uid_next,
                    last_uid=func.greatest(
                        select(func.coalesce(func.max(Message.uid), 0))
                        .where(Message.folder_id == folder_id)
                        .scalar_subquery(),
                        cursor.listed_up_to,
                    ),
                )
            )


async def refresh_counts(session: AsyncSession, org_id: UUID, folder_id: UUID) -> None:
    """A folder's unread and total counts from its rows."""
    base = select(func.count()).where(Message.folder_id == folder_id, Message.org_id == org_id)
    await session.execute(
        update(Folder)
        .where(Folder.id == folder_id)
        .values(
            unread=base.where(~Message.seen).scalar_subquery(),
            total=base.scalar_subquery(),
            updated_at=datetime.now(UTC),
        )
    )


def _nest(rows: dict[str, Folder], remote: Sequence[RemoteFolder]) -> None:
    """A folder's parent is the listed folder its server name continues; system ones nest none."""
    for item in remote:
        parent_name, cut, _ = item.remote_name.rpartition(item.separator)
        parent = rows.get(parent_name) if cut else None
        row = rows[item.remote_name]
        row.parent_id = parent.id if parent is not None and parent.role == "other" else None
