"""One sync pass of an account's mailbox (ADR 0100).

The pass holds the mailbox's lock, so two passes never interleave, and works in one IMAP
session in a worker thread. Each batch it fetches is written at once through the event loop,
so memory holds one batch, not the folder. A pass is idempotent: a message is stored once per
`(folder, uid)`, and a pass that stops half-way resumes from the folder's cursor.
"""

import asyncio
from collections.abc import Awaitable, Callable, Coroutine
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Final
from uuid import UUID

import structlog

from gorbusha.core.kv.locks import DistributedLocks, LockOutagePolicy
from gorbusha.features.mail.application.facts import SyncResult
from gorbusha.features.mail.application.mailbox_access import MailboxGate
from gorbusha.features.mail.application.sync_store import (
    FlagWindow,
    FolderCursor,
    StoredFolder,
    SyncStore,
)
from gorbusha.features.mail.infrastructure.imap import ImapClient, ImapSession

SYNC_LOCK: Final = timedelta(minutes=5)
# Первый проход берёт самые новые письма папки, дальше — все новые пачками.
FIRST_PASS: Final = 300
PASS_LIMIT: Final = 1_000
BATCH: Final = 20
FLAG_WINDOW: Final = 2_000
BRIDGE_TIMEOUT: Final = 300.0
log = structlog.stdlib.get_logger(__name__)

type Readings = Callable[[UUID, list[UUID]], Awaitable[None]]
type Announce = Callable[[UUID, dict[str, object]], Awaitable[None]]


@dataclass(slots=True)
class _Tally:
    folders: int = 0
    added: int = 0
    changed: int = 0


class MailSync:
    """Brings the account's mirror up to the server."""

    def __init__(
        self,
        gate: MailboxGate,
        store: SyncStore,
        locks: DistributedLocks,
        readings: Readings,
        announce: Announce,
    ) -> None:
        self._gate = gate
        self._store = store
        self._locks = locks
        self._readings = readings
        self._announce = announce

    async def sync(self, org_id: UUID) -> SyncResult:
        """One pass; an empty result when another pass of the same mailbox is running."""
        async with self._locks.hold(
            f"mail.sync.{org_id}", ttl=SYNC_LOCK, outage=LockOutagePolicy.FAIL_OPEN
        ) as lease:
            if lease is None:
                return SyncResult(0, 0, 0)
            loop = asyncio.get_running_loop()
            tally = _Tally()
            to_read: list[UUID] = []

            async def work(client: ImapClient) -> None:
                await client.run(
                    lambda session: self._pass(session, org_id, (loop, tally, to_read))
                )

            await self._gate.imap(org_id, work)
        await self._gate.synced(org_id)
        if to_read:
            await self._readings(org_id, to_read)
        if tally.added or tally.changed:
            await self._announce(
                org_id, {"type": "mail.changed", "added": tally.added, "changed": tally.changed}
            )
        return SyncResult(tally.folders, tally.added, tally.changed, tuple(to_read))

    def _pass(
        self,
        session: ImapSession,
        org_id: UUID,
        context: tuple[asyncio.AbstractEventLoop, _Tally, list[UUID]],
    ) -> None:
        loop, tally, to_read = context

        def call[T](coroutine: Coroutine[Any, Any, T]) -> T:
            return asyncio.run_coroutine_threadsafe(coroutine, loop).result(BRIDGE_TIMEOUT)

        remote = session.folders()
        stored = call(self._store.folders(org_id, remote))
        tally.folders = len(stored)
        for folder in stored.values():
            self._folder(session, org_id, folder, (call, tally, to_read))

    def _folder(
        self,
        session: ImapSession,
        org_id: UUID,
        folder: StoredFolder,
        context: tuple[Callable[[Coroutine[Any, Any, Any]], Any], _Tally, list[UUID]],
    ) -> None:
        call, tally, to_read = context
        state = session.select(folder.remote_name)
        if folder.uid_validity is not None and state.uid_validity != folder.uid_validity:
            log.info("UIDVALIDITY папки сменился", org_id=str(org_id), folder=str(folder.id))
            call(self._store.reset(org_id, folder.id, state.uid_validity))
            folder = StoredFolder(folder.id, folder.remote_name, folder.role, state.uid_validity, 0)
        listed = session.uids_after(folder.last_uid) if state.exists else []
        if folder.last_uid == 0:
            listed = listed[-FIRST_PASS:]
        listed = listed[:PASS_LIMIT]
        for start in range(0, len(listed), BATCH):
            fetched = session.fetch(listed[start : start + BATCH])
            stored, added = call(self._store.add(org_id, folder, fetched))
            to_read.extend(added)
            tally.added += stored
        first = call(self._store.flag_window(org_id, folder.id, FLAG_WINDOW))
        if first and state.exists:
            flags = session.flags(first)
            window = FlagWindow(first, state.uid_next, flags)
            tally.changed += call(self._store.reconcile(org_id, folder.id, window))
        cursor = FolderCursor(state.uid_validity, state.uid_next, max(listed, default=0))
        call(self._store.settle(org_id, folder.id, cursor))
