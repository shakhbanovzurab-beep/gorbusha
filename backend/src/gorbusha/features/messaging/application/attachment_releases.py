"""Giving a deleted message's files back to files (G4.3).

The database's trigger names the held object of every deleted attachment in the deleting
transaction. Messaging gives its own deletions back right after their commit and in a tick
every 15 minutes; each sender's batch goes in their personal transaction, which frees their
storage, and the objects no one names are deleted after its commit.
"""

from collections import defaultdict
from collections.abc import Collection
from datetime import timedelta
from typing import Final
from uuid import UUID

import structlog
from sqlalchemy import delete, select

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.files.contracts.held_objects import HELD_OBJECTS
from gorbusha.features.messaging.infrastructure.records import MessageAttachmentRelease

RELEASES = MessageAttachmentRelease
BATCH: Final = 500
TICK_EVERY: Final = timedelta(minutes=15)
log = structlog.stdlib.get_logger(__name__)


class MessageAttachmentReleases:
    """Gives the held objects of deleted message attachments back to files."""

    def __init__(self, transactions: HomeTransactions, ports: PortDirectory) -> None:
        self._transactions = transactions
        self._ports = ports

    async def owner(self, scope: TenancyScope) -> int:
        """Give back what this person's deletions left; how many went."""
        if scope.user_id is None:
            return 0
        personal = TenancyScope(scope.home, scope.user_id)
        async with self._transactions.begin(personal, read_only=True) as session:
            held_ids = list(
                await session.scalars(
                    select(RELEASES.held_object_id)
                    .where(RELEASES.user_id == scope.user_id)
                    .limit(BATCH)
                )
            )
        await self._give(personal, held_ids)
        return len(held_ids)

    async def drain(self, home: Home) -> int:
        """The tick: every sender's waiting batch; how many went."""
        async with self._transactions.begin(
            TenancyScope(home), read_only=True, sweep=True
        ) as session:
            rows = (
                await session.execute(
                    select(RELEASES.held_object_id, RELEASES.user_id)
                    .order_by(RELEASES.created_at)
                    .limit(BATCH)
                )
            ).all()
        owners: defaultdict[UUID, list[UUID]] = defaultdict(list)
        for held_id, user_id in rows:
            owners[user_id].append(held_id)
        for user_id, held_ids in owners.items():
            await self._give(TenancyScope(home, user_id), held_ids)
        if rows:
            log.info(
                "Объекты удалённых вложений сообщений возвращены files",
                home=home.value,
                count=len(rows),
            )
        return len(rows)

    async def _give(self, scope: TenancyScope, held_ids: Collection[UUID]) -> None:
        if not held_ids:
            return
        held = self._ports.get(HELD_OBJECTS)
        async with self._transactions.begin(scope) as session:
            keys = await held.release(session, held_ids)
            await session.execute(
                delete(RELEASES).where(RELEASES.held_object_id.in_(list(held_ids)))
            )
        await held.discard(scope.home, keys)
