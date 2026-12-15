"""What one sync pass writes: folders, new messages with their files, flags and expunges."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

import structlog
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.storage.port import ObjectStorage
from gorbusha.features.mail.domain.parsing import ParsedAttachment, has_files, parse_message
from gorbusha.features.mail.infrastructure.imap_replies import RemoteFolder, RemoteMessage
from gorbusha.features.mail.infrastructure.message_records import Attachment, Folder, Message
from gorbusha.features.mail.infrastructure.reading_records import Reading

log = structlog.stdlib.get_logger(__name__)
# Leo читает входящие и отправленные: во вторых — обещания самого человека.
READ_ROLES = frozenset({"inbox", "sent"})


@dataclass(frozen=True, slots=True)
class StoredFolder:
    id: UUID
    remote_name: str
    role: str
    uid_validity: int | None
    last_uid: int


@dataclass(frozen=True, slots=True)
class FlagWindow:
    """The server's flags of a folder's newest messages, from `first_uid` up to `uid_next`."""

    first_uid: int
    uid_next: int | None
    flags: Mapping[int, frozenset[str]]


@dataclass(frozen=True, slots=True)
class FolderCursor:
    """Where a pass left a folder: its UIDVALIDITY, UIDNEXT and the highest UID it listed."""

    uid_validity: int | None
    uid_next: int | None
    listed_up_to: int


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
        parsed = parse_message(remote.raw)
        message_id = new_id()
        lowered = {flag.lower() for flag in remote.flags}
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            existing = await session.scalar(
                select(Message.id).where(Message.folder_id == folder.id, Message.uid == remote.uid)
            )
            if existing is not None:
                return None
            session.add(
                Message(
                    id=message_id,
                    org_id=org_id,
                    folder_id=folder.id,
                    uid=remote.uid,
                    message_id=parsed.message_id,
                    in_reply_to=parsed.in_reply_to,
                    reference_ids=parsed.reference_ids,
                    thread_key=parsed.thread_key,
                    subject=parsed.subject,
                    from_name=parsed.from_name,
                    from_address=parsed.from_address,
                    to_addresses=[{"name": a.name, "address": a.address} for a in parsed.to],
                    cc_addresses=[{"name": a.name, "address": a.address} for a in parsed.cc],
                    sent_at=parsed.sent_at,
                    received_at=datetime.now(UTC),
                    size_bytes=min(remote.size, 2_000_000_000),
                    seen="\\seen" in lowered,
                    starred="\\flagged" in lowered,
                    answered="\\answered" in lowered,
                    draft="\\draft" in lowered,
                    bulk=parsed.bulk,
                    has_attachments=has_files(parsed),
                    snippet=parsed.snippet,
                    body_text=parsed.body_text,
                    body_html=parsed.body_html,
                )
            )
            await session.flush()
            await self._store_files(session, org_id, message_id, parsed.attachments)
            if folder.role in READ_ROLES:
                session.add(Reading(message_id=message_id, org_id=org_id, status="pending"))
        return message_id

    async def _store_files(
        self,
        session: AsyncSession,
        org_id: UUID,
        message_id: UUID,
        files: Sequence[ParsedAttachment],
    ) -> None:
        for item in files:
            key = attachment_key(org_id, message_id, item.id, item.filename)
            await self._objects.put(key, item.content, content_type=item.content_type)
            session.add(
                Attachment(
                    id=new_id(),
                    org_id=org_id,
                    message_id=message_id,
                    filename=item.filename,
                    content_type=item.content_type,
                    size_bytes=len(item.content),
                    object_key=key,
                    content_id=item.content_id,
                )
            )

    async def reconcile(self, org_id: UUID, folder_id: UUID, window: FlagWindow) -> int:
        """Apply the server's flags; drop the messages it expunged. How many rows changed."""
        changed = 0
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            rows = list(
                await session.scalars(
                    select(Message).where(
                        Message.folder_id == folder_id, Message.uid >= window.first_uid
                    )
                )
            )
            gone: list[UUID] = []
            for row in rows:
                flags = window.flags.get(row.uid)
                if flags is None:
                    if window.uid_next is None or row.uid < window.uid_next:
                        gone.append(row.id)
                    continue
                lowered = {flag.lower() for flag in flags}
                state = ("\\seen" in lowered, "\\flagged" in lowered, "\\answered" in lowered)
                if state != (row.seen, row.starred, row.answered):
                    row.seen, row.starred, row.answered = state
                    row.updated_at = datetime.now(UTC)
                    changed += 1
            if gone:
                await session.execute(delete(Message).where(Message.id.in_(gone)))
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


def attachment_key(org_id: UUID, message_id: UUID, attachment_id: str, filename: str) -> str:
    """The bucket key of one attachment, with a filename safe for a URL path."""
    safe = "".join(c if c.isalnum() or c in "._-" else "_" for c in filename)[:100]
    return f"mail/{org_id}/{message_id}/{attachment_id}/{safe}"


def _nest(rows: dict[str, Folder], remote: Sequence[RemoteFolder]) -> None:
    """A folder's parent is the listed folder its server name continues; system ones nest none."""
    for item in remote:
        parent_name, cut, _ = item.remote_name.rpartition(item.separator)
        parent = rows.get(parent_name) if cut else None
        row = rows[item.remote_name]
        row.parent_id = parent.id if parent is not None and parent.role == "other" else None
