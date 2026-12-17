"""Imports of one person, one at a time: a lock held until the transaction ends.

`RecordingEnded` and `RecordingReady` may run at once and both look for an existing
import before inserting; without the lock each sees none and makes its own meeting and
run. Every import creation takes this lock before it checks, so the second waits for the
first to commit and answers its run. A transaction-scoped advisory lock needs no row and
is released by commit or rollback, also behind PgBouncer; the person's half of the key is
PostgreSQL's `hashtext` of their id, and two people sharing it only wait for each other.
"""

from typing import Final
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

# Пространство ключей блокировок импортов записей (ASCII «Imp»).
IMPORTS_LOCK_SPACE: Final = 0x496D70


async def hold_import_lock(session: AsyncSession, user_id: UUID) -> None:
    """Wait for and hold the person's import lock until the caller's transaction ends."""
    key = func.hashtext(str(user_id))
    await session.execute(select(func.pg_advisory_xact_lock(IMPORTS_LOCK_SPACE, key)))
