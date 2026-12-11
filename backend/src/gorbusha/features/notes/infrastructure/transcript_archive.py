"""The transcript archive's storage: gzipped lines in the bucket and the guarded drop.

A meeting's lines are a few megabytes at most — six hours of speech — so an archive is put
and read whole; compressing and inflating run in a worker thread, off the event loop. A
month's partition goes only through the migration role's `notes_drop_archived_partition`,
which checks every meeting in it before the drop (plan step 20).
"""

import asyncio
import gzip
from datetime import date
from enum import StrEnum
from typing import Final

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.storage.port import ObjectStorage
from gorbusha.features.notes.domain.transcript_archive import ArchivedLine, decode_lines

ARCHIVE_TYPE: Final = "application/gzip"
READ_CHUNK: Final = 1024 * 1024


class PartitionDrop(StrEnum):
    """What the guarded drop did with a month's partition."""

    DROPPED = "dropped"
    ABSENT = "absent"
    UNARCHIVED = "unarchived"
    # Блокировку родителя не дали за 2 с: удаление повторит следующий такт.
    DEFERRED = "deferred"


class TranscriptArchive:
    """Archived lines's bucket."""

    def __init__(self, objects: ObjectStorage) -> None:
        self._objects = objects

    async def put(self, key: str, lines: bytes) -> None:
        """Store a meeting's uncompressed lines under `key`, gzipped."""
        body = await asyncio.to_thread(gzip.compress, lines, mtime=0)
        await self._objects.put(key, body, content_type=ARCHIVE_TYPE)

    async def raw(self, key: str) -> bytes:
        """A meeting's uncompressed lines as they were put."""
        async with self._objects.open(key) as stream:
            parts = [chunk async for chunk in stream.chunks(READ_CHUNK)]
        return await asyncio.to_thread(gzip.decompress, b"".join(parts))

    async def lines(self, key: str) -> list[ArchivedLine]:
        """A meeting's archived lines in `seq` order."""
        return decode_lines(await self.raw(key))

    async def delete(self, key: str) -> None:
        """Remove an archive no meeting points at."""
        await self._objects.delete(key)


async def drop_archived_month(session: AsyncSession, month: date) -> PartitionDrop:
    """Ask the owner's function to drop a month's partition; it refuses an unarchived one."""
    answer = await session.scalar(
        select(func.notes_drop_archived_partition(month.strftime("%Y%m")))
    )
    return PartitionDrop(str(answer))
