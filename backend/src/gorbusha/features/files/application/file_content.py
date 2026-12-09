"""The text of a person's own files, written by Leo (files step 9).

A create stores the bytes the server made from the model's text under the person's file key
before its row is written, charges them to the plan and publishes `files.file.uploaded`. A
write keeps the key, stores the new text and moves the person's usage by the difference; if
the row cannot change the caller puts the old bytes back. No transaction is held across a
storage call (target architecture §14 rule 8), and both changes act on the person's own
plain-text files only.
"""

from collections.abc import Mapping
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Final
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.storage.port import ObjectStorage
from gorbusha.features.billing.contracts import ENTITLEMENTS
from gorbusha.features.files.application.file_edits import FileEdits, check_folder
from gorbusha.features.files.application.leo_use import candidate, leo_folders, own_folders
from gorbusha.features.files.application.uploads import storage_refusal
from gorbusha.features.files.contracts.events import FileUploaded, LeoReindexRequested
from gorbusha.features.files.domain.keys import PersonOwner, file_key
from gorbusha.features.files.domain.kinds import extension_of, kind_of, plain_text
from gorbusha.features.files.domain.quota import storage_limit
from gorbusha.features.files.infrastructure import usage_store
from gorbusha.features.files.infrastructure.file_records import FileFolderRecord, StorageFileRecord
from gorbusha.features.identity.contracts import Principal

# Содержимое инструмента — текст: им можно создать или заменить только текстовый файл.
CONTENT_MAX: Final = 200_000
WRITABLE_EXTENSIONS: Final = frozenset({"txt", "md", "csv", "json"})
CONTENT_TYPES: Final[Mapping[str, str]] = {
    "txt": "text/plain",
    "md": "text/markdown",
    "csv": "text/csv",
    "json": "application/json",
}


def text_bytes(content: str) -> bytes:
    """The text as the UTF-8 bytes a file holds."""
    return content.encode()


def content_type_of(name: str) -> str:
    """The media type a writable name gets."""
    return CONTENT_TYPES.get(extension_of(name), "text/plain")


def writable(name: str) -> bool:
    """Whether Leo may make or replace a file of this name with text."""
    return extension_of(name) in WRITABLE_EXTENSIONS


class FileContent:
    """The bytes and rows of the person's own text files, changed by Leo."""

    def __init__(
        self,
        ports: PortDirectory,
        objects: Mapping[Home, ObjectStorage],
        services: tuple[EventOutbox, FileEdits],
    ) -> None:
        self._ports, self._objects = ports, objects
        self._outbox, self._edits = services

    async def limit(self, principal: Principal) -> int | None:
        """The person's File Manager limit in bytes; None when unlimited."""
        snapshot = await self._ports.get(ENTITLEMENTS).snapshot(principal.home, principal.user_id)
        return storage_limit(snapshot.limits.file_manager_gb)

    def key(self, user_id: UUID, file_id: UUID) -> str:
        """Where the person's new file's bytes go."""
        return file_key(PersonOwner(user_id), file_id)

    async def file(
        self, session: AsyncSession, principal: Principal, file_id: UUID
    ) -> StorageFileRecord | None:
        """One of the person's own visible files, or None."""
        return await session.scalar(
            self._edits.own_files(principal).where(StorageFileRecord.id == file_id)
        )

    async def folder(
        self, session: AsyncSession, user_id: UUID, folder_id: UUID
    ) -> FileFolderRecord | None:
        """One of the person's folders, or None."""
        return await session.scalar(own_folders(user_id).where(FileFolderRecord.id == folder_id))

    async def store(self, principal: Principal, key: str, body: bytes, content_type: str) -> None:
        """Store the bytes the server made itself, outside any transaction."""
        await self._objects[principal.home].put(key, body, content_type=content_type)

    async def read(self, principal: Principal, key: str) -> bytes:
        """All bytes of an object up to the content cap; the caller checked its size."""
        async with self._objects[principal.home].open(key) as stream:
            chunks = [chunk async for chunk in stream.chunks(64 * 1024)]
        return b"".join(chunks)

    async def forget(self, principal: Principal, key: str) -> None:
        """Delete an object written for a change that did not happen."""
        await self._objects[principal.home].delete(key)

    async def add(
        self,
        session: AsyncSession,
        principal: Principal,
        file_id: UUID,
        values: tuple[str, str, UUID | None, bytes],
        limit: int | None,
    ) -> StorageFileRecord:
        """Make the person's file of the text; the bytes are stored already."""
        name, content_type, folder_id, body = values
        existing = await session.get(StorageFileRecord, file_id)
        if existing is not None:
            if (
                existing.user_id == principal.user_id
                and existing.org_id is None
                and existing.deleted_at is None
            ):
                return existing
            raise AppError("file_exists", HTTPStatus.CONFLICT)
        if limit == 0:
            raise storage_refusal(limit)
        await usage_store.lock(session, principal.user_id)
        folders = list(await session.scalars(own_folders(principal.user_id)))
        check_folder(folders, folder_id)
        if not await usage_store.charge(session, principal.user_id, len(body), limit):
            raise storage_refusal(limit)
        now = datetime.now(UTC)
        record = StorageFileRecord(
            id=file_id, user_id=principal.user_id, folder_id=folder_id, name=name,
            content_type=content_type, size_bytes=len(body),
            object_key=self.key(principal.user_id, file_id), created_at=now, modified_at=now,
        )  # fmt: skip
        session.add(record)
        await session.flush()
        await self._outbox.add(
            session,
            FileUploaded(
                file_id=file_id, user_id=principal.user_id, size_bytes=len(body),
                kind=kind_of(name).value,
            ),
        )  # fmt: skip
        return record

    async def replace(
        self,
        session: AsyncSession,
        principal: Principal,
        file_id: UUID,
        body: bytes,
        limit: int | None,
    ) -> StorageFileRecord:
        """Replace the text of the person's file; the bytes are stored already."""
        await usage_store.lock(session, principal.user_id)
        record = await self._edits.own(session, principal, file_id)
        if not plain_text(record.name):
            raise AppError("file_not_text", HTTPStatus.CONFLICT)
        delta = len(body) - record.size_bytes
        if delta > 0 and not await usage_store.charge(session, principal.user_id, delta, limit):
            raise storage_refusal(limit)
        if delta < 0:
            await usage_store.free(session, principal.user_id, -delta)
        record.size_bytes = len(body)
        record.modified_at = datetime.now(UTC)
        await session.flush()
        in_leo = leo_folders(list(await session.scalars(own_folders(principal.user_id))))
        if candidate(record, in_leo).used:
            await self._outbox.add(
                session, LeoReindexRequested(file_id=file_id, user_id=principal.user_id)
            )
        return record
