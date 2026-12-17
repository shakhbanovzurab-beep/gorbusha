"""Changing messages: flags, moves, deletion and labels, in bulk (ADR 0100).

The server changes first, in one IMAP session for the whole batch; the mirror follows. A
failure on the server raises and leaves the mirror as it was, so the cabinet never shows a
change the mailbox did not take.
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Final
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.mail.application.facts import FlagChange
from gorbusha.features.mail.application.mailbox_access import MailboxGate
from gorbusha.features.mail.application.sync_store import refresh_counts
from gorbusha.features.mail.infrastructure.client_records import Label, MessageLabel
from gorbusha.features.mail.infrastructure.imap import ImapSession
from gorbusha.features.mail.infrastructure.message_records import Folder, Message

BATCH_MAX: Final = 500


@dataclass(frozen=True, slots=True)
class _Target:
    id: UUID
    folder_id: UUID
    folder: str
    role: str
    uid: int


class MailChanges:
    """Flags, moves, deletion and labels of the account's messages."""

    def __init__(self, transactions: Transactions, gate: MailboxGate) -> None:
        self._transactions = transactions
        self._gate = gate

    async def flag(self, org_id: UUID, ids: Sequence[UUID], change: FlagChange) -> int:
        """Set read and important flags of messages; how many changed."""
        targets = await self._targets(org_id, ids)
        wanted = (("\\Seen", change.seen), ("\\Flagged", change.starred))
        stores = [(flag, on) for flag, on in wanted if on is not None]

        def work(session: ImapSession) -> None:
            for folder, items in _by_folder(targets).items():
                session.select(folder, readonly=False)
                for item in items:
                    for flag, on in stores:
                        session.store(item.uid, flag, on=bool(on))

        await self._gate.imap(org_id, lambda client: client.run(work))
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            rows = list(
                await session.scalars(
                    select(Message).where(Message.id.in_([t.id for t in targets]))
                )
            )
            for row in rows:
                if change.seen is not None:
                    row.seen = change.seen
                if change.starred is not None:
                    row.starred = change.starred
                row.updated_at = datetime.now(UTC)
            for folder_id in {t.folder_id for t in targets}:
                await refresh_counts(session, org_id, folder_id)
        return len(targets)

    async def move(self, org_id: UUID, ids: Sequence[UUID], folder_id: UUID) -> int:
        """Move messages to a folder; the server gives each its new UID."""
        targets = [t for t in await self._targets(org_id, ids) if t.folder_id != folder_id]
        target_name = await self._folder_name(org_id, folder_id)
        moved: dict[UUID, int | None] = {}

        def work(session: ImapSession) -> None:
            for folder, items in _by_folder(targets).items():
                session.select(folder, readonly=False)
                for item in items:
                    moved[item.id] = session.move(item.uid, target_name)

        await self._gate.imap(org_id, lambda client: client.run(work))
        await self._settle_moves(org_id, targets, folder_id, moved)
        return len(targets)

    async def remove(self, org_id: UUID, ids: Sequence[UUID]) -> int:
        """Move messages to the trash; messages already there are deleted for good."""
        targets = await self._targets(org_id, ids)
        trash = await self._role_folder(org_id, "trash")
        final = [t for t in targets if t.role == "trash" or trash is None]
        to_trash = [t for t in targets if t not in final]
        removed = 0
        if to_trash and trash is not None:
            removed += await self.move(org_id, [t.id for t in to_trash], trash)
        if final:
            await self._expunge(org_id, final)
            removed += len(final)
        return removed

    async def read_all(self, org_id: UUID, folder_id: UUID) -> int:
        """Mark every unread message of a folder read."""
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            ids = list(
                await session.scalars(
                    select(Message.id)
                    .where(Message.folder_id == folder_id, Message.org_id == org_id, ~Message.seen)
                    .limit(BATCH_MAX)
                )
            )
        return await self.flag(org_id, ids, FlagChange(seen=True)) if ids else 0

    async def label(self, org_id: UUID, ids: Sequence[UUID], label_id: UUID, *, on: bool) -> int:
        """Put a label on messages or take it off; labels stay on the platform."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            label = await session.scalar(
                select(Label.id).where(Label.id == label_id, Label.org_id == org_id)
            )
            if label is None:
                raise AppError("label_not_found", HTTPStatus.NOT_FOUND)
            own = list(
                await session.scalars(
                    select(Message.id).where(Message.id.in_(ids), Message.org_id == org_id)
                )
            )
            if on and own:
                await session.execute(
                    insert(MessageLabel)
                    .values(
                        [{"message_id": m, "label_id": label_id, "org_id": org_id} for m in own]
                    )
                    .on_conflict_do_nothing()
                )
            elif own:
                await session.execute(
                    delete(MessageLabel).where(
                        MessageLabel.label_id == label_id, MessageLabel.message_id.in_(own)
                    )
                )
        return len(own)

    async def _expunge(self, org_id: UUID, targets: Sequence[_Target]) -> None:
        def work(session: ImapSession) -> None:
            for folder, items in _by_folder(targets).items():
                session.select(folder, readonly=False)
                for item in items:
                    session.store(item.uid, "\\Deleted", on=True)
                session.expunge()

        await self._gate.imap(org_id, lambda client: client.run(work))
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            await session.execute(delete(Message).where(Message.id.in_([t.id for t in targets])))
            for folder_id in {t.folder_id for t in targets}:
                await refresh_counts(session, org_id, folder_id)

    async def _settle_moves(
        self,
        org_id: UUID,
        targets: Sequence[_Target],
        folder_id: UUID,
        moved: dict[UUID, int | None],
    ) -> None:
        targets_ids = [t.id for t in targets]
        new_uids = {uid for uid in moved.values() if uid is not None}
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            taken = (
                set(
                    await session.scalars(
                        select(Message.uid).where(
                            Message.folder_id == folder_id, Message.uid.in_(new_uids)
                        )
                    )
                )
                if new_uids
                else set()
            )
            rows = {
                row.id: row
                for row in await session.scalars(select(Message).where(Message.id.in_(targets_ids)))
            }
            losers: list[UUID] = []
            now = datetime.now(UTC)
            for item in targets:
                new_uid = moved.get(item.id)
                row = rows.get(item.id)
                if row is None:
                    continue
                if new_uid is None or new_uid in taken:
                    # Сервер не назвал новый UID (или его уже забрала синхронизация): письмо
                    # придёт в папку со следующим проходом, а эта строка уйдёт.
                    losers.append(row.id)
                    continue
                taken.add(new_uid)
                row.folder_id, row.uid, row.updated_at = folder_id, new_uid, now
            if losers:
                await session.execute(delete(Message).where(Message.id.in_(losers)))
            await session.flush()
            for touched in {t.folder_id for t in targets} | {folder_id}:
                await refresh_counts(session, org_id, touched)

    async def _targets(self, org_id: UUID, ids: Sequence[UUID]) -> list[_Target]:
        if not ids:
            return []
        if len(ids) > BATCH_MAX:
            raise AppError("too_many_messages", HTTPStatus.UNPROCESSABLE_CONTENT)
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            rows = await session.execute(
                select(Message.id, Message.folder_id, Folder.remote_name, Folder.role, Message.uid)
                .join(Folder, Folder.id == Message.folder_id)
                .where(Message.id.in_(list(ids)), Message.org_id == org_id)
            )
            found = [_Target(*row) for row in rows]
        if not found:
            raise AppError("message_not_found", HTTPStatus.NOT_FOUND)
        return found

    async def _folder_name(self, org_id: UUID, folder_id: UUID) -> str:
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            name = await session.scalar(
                select(Folder.remote_name).where(Folder.id == folder_id, Folder.org_id == org_id)
            )
        if name is None:
            raise AppError("folder_not_found", HTTPStatus.NOT_FOUND)
        return name

    async def _role_folder(self, org_id: UUID, role: str) -> UUID | None:
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            return await session.scalar(
                select(Folder.id).where(Folder.org_id == org_id, Folder.role == role)
            )


def _by_folder(targets: Sequence[_Target]) -> dict[str, list[_Target]]:
    grouped: dict[str, list[_Target]] = defaultdict(list)
    for item in targets:
        grouped[item.folder].append(item)
    return grouped
