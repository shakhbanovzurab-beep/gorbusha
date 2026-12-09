"""Files a recorder wrote straight into a person's storage, adopted into File Manager (A7 of
meetings; `contracts.written_files`).

The key is the person's file key for the id the writer was given (ADR 0055), so adopting is a
row and a charge: the File Manager file under that id, at the root, not used by Leo, its bytes
added to the person's used storage whatever the limit — the bytes exist already, and the quota
rules (FL-D2) act on a person over it — and `files.file.uploaded`. A repeat answers the file.
"""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.billing.contracts import ENTITLEMENTS
from gorbusha.features.files.contracts.events import FileUploaded
from gorbusha.features.files.contracts.written_files import WrittenFile
from gorbusha.features.files.domain.keys import PersonOwner, file_key
from gorbusha.features.files.domain.kinds import kind_of
from gorbusha.features.files.domain.quota import storage_limit
from gorbusha.features.files.infrastructure import usage_store
from gorbusha.features.files.infrastructure.file_records import FileFolderRecord, StorageFileRecord
from gorbusha.features.files.infrastructure.usage_store import USAGE


class WrittenFilesService:
    """The `files.written_files` binding."""

    def __init__(
        self, transactions: HomeTransactions, ports: PortDirectory, outbox: EventOutbox
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._outbox = outbox

    def key_for(self, user_id: UUID, file_id: UUID) -> str:
        """The person's file key for the id."""
        return file_key(PersonOwner(user_id), file_id)

    async def bytes_left(self, home: Home, user_id: UUID) -> int | None:
        """The person's free storage by their plan; None when unlimited."""
        snapshot = await self._ports.get(ENTITLEMENTS).snapshot(home, user_id)
        limit = storage_limit(snapshot.limits.file_manager_gb)
        if limit is None:
            return None
        async with self._transactions.begin(TenancyScope(home, user_id), read_only=True) as session:
            row = (
                await session.execute(
                    select(USAGE.used_bytes, USAGE.reserved_bytes).where(USAGE.user_id == user_id)
                )
            ).first()
        used = 0 if row is None else row.used_bytes + row.reserved_bytes
        return max(0, limit - used)

    async def _folder(self, session: AsyncSession, user_id: UUID, name: str | None) -> UUID | None:
        """The person's folder with this name, made on first use; None keeps the root."""
        if not name:
            return None
        found = await session.scalar(
            select(FileFolderRecord.id)
            .where(FileFolderRecord.user_id == user_id, FileFolderRecord.name == name)
            .limit(1)
        )
        if found is not None:
            return found
        folder = FileFolderRecord(id=new_id(), user_id=user_id, name=name)
        session.add(folder)
        await session.flush()
        return folder.id

    async def adopt(self, session: AsyncSession, written: WrittenFile) -> UUID:
        """The object as the person's file; the same file on a repeat."""
        existing = await session.get(StorageFileRecord, written.file_id)
        if existing is not None:
            return existing.id
        now = datetime.now(UTC)
        folder_id = await self._folder(session, written.user_id, written.folder_name)
        session.add(
            StorageFileRecord(
                id=written.file_id, user_id=written.user_id, name=written.name,
                content_type=written.content_type, size_bytes=written.size_bytes,
                object_key=self.key_for(written.user_id, written.file_id),
                folder_id=folder_id,
                created_at=now, modified_at=now,
            )
        )  # fmt: skip
        await session.flush()
        await usage_store.add_used(session, written.user_id, written.size_bytes)
        await self._outbox.add(
            session,
            FileUploaded(
                file_id=written.file_id, user_id=written.user_id,
                size_bytes=written.size_bytes, kind=kind_of(written.name).value,
            ),
        )  # fmt: skip
        return written.file_id
