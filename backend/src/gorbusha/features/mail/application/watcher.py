"""The mailbox watcher beside the `default` workers: IMAP IDLE per mailbox (ADR 0100).

Each ready mailbox gets one watcher across the plane: a Valkey lease, renewed while it runs,
keeps a second replica off it. A watcher waits in IDLE on the inbox in its own thread (IDLE
blocks for minutes, so it never takes a slot of the shared pool), syncs when the server says
something changed, and otherwise syncs every 2 minutes while a cabinet has the mail open and
every 10 minutes when none does, so other folders and other clients' changes arrive too.
A failing mailbox backs off up to 10 minutes; a stopped worker aborts every IDLE at once.
"""

import asyncio
import contextlib
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Final
from uuid import UUID

import structlog
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.kv.locks import DistributedLocks, LockOutagePolicy
from gorbusha.features.mail.application.mailbox_access import MailboxGate
from gorbusha.features.mail.infrastructure.imap import (
    ImapClient,
    ImapSession,
    ImapUnavailableError,
    MailboxAuthError,
)
from gorbusha.features.mail.infrastructure.records import Mailbox

IDLE_SECONDS: Final = 120
SCAN_EVERY: Final = 30.0
LEASE: Final = timedelta(seconds=90)
WATCHED_SYNC: Final = 120.0
QUIET_SYNC: Final = 600.0
BACKOFF_MAX: Final = 600.0
log = structlog.stdlib.get_logger(__name__)


@dataclass(slots=True)
class _Watch:
    task: asyncio.Task[None] | None = None
    sessions: list[ImapSession] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class WatchParts:
    transactions: Transactions
    gate: MailboxGate
    locks: DistributedLocks
    sync: Callable[[UUID], Awaitable[object]]
    watched: Callable[[UUID], Awaitable[bool]]
    capacity: int


class MailWatcher:
    """Watches the plane's ready mailboxes from one worker process."""

    def __init__(self, parts: WatchParts) -> None:
        self._parts = parts
        self._watches: dict[UUID, _Watch] = {}
        self._threads = ThreadPoolExecutor(
            max_workers=max(parts.capacity, 1), thread_name_prefix="mail-idle"
        )

    @contextlib.asynccontextmanager
    async def running(self) -> AsyncIterator[None]:
        """Watch while the worker takes tasks."""
        supervisor = asyncio.create_task(self._supervise())
        try:
            yield
        finally:
            supervisor.cancel()
            await asyncio.gather(supervisor, return_exceptions=True)
            await self._stop_all()
            self._threads.shutdown(wait=False, cancel_futures=True)

    async def _supervise(self) -> None:
        while True:
            try:
                await self._scan()
            except (AppError, SQLAlchemyError, OSError, TimeoutError) as error:
                # Сбой базы не должен останавливать наблюдение: следующий обход повторит.
                log.warning("Обход почтовых ящиков не удался", error=type(error).__name__)
            await asyncio.sleep(SCAN_EVERY)

    async def _scan(self) -> None:
        async with self._parts.transactions.begin(
            TenancyScope(), read_only=True, sweep=True
        ) as session:
            ready = set(
                await session.scalars(select(Mailbox.org_id).where(Mailbox.status == "ready"))
            )
        for org_id in list(self._watches):
            task = self._watches[org_id].task
            if org_id not in ready or task is None or task.done():
                await self._stop(org_id)
        for org_id in ready - set(self._watches):
            if len(self._watches) >= self._parts.capacity:
                break
            watch = _Watch()
            watch.task = asyncio.create_task(self._leased(org_id, watch))
            self._watches[org_id] = watch

    async def _stop(self, org_id: UUID) -> None:
        watch = self._watches.pop(org_id, None)
        if watch is None or watch.task is None:
            return
        for session in list(watch.sessions):
            session.abort()
        watch.task.cancel()
        await asyncio.gather(watch.task, return_exceptions=True)

    async def _leased(self, org_id: UUID, watch: _Watch) -> None:
        """Watch while this process holds the mailbox's lease; another holder ends the task."""
        async with self._parts.locks.hold(
            f"mail.watch.{org_id}", ttl=LEASE, outage=LockOutagePolicy.FAIL_CLOSED
        ) as lease:
            if lease is None:
                return
            watching = asyncio.create_task(self._watch(org_id, watch))
            try:
                while not watching.done():
                    await asyncio.wait({watching}, timeout=LEASE.total_seconds() / 3)
                    if not watching.done() and not await lease.extend(LEASE):
                        break
            finally:
                for session in list(watch.sessions):
                    session.abort()
                watching.cancel()
                await asyncio.gather(watching, return_exceptions=True)

    async def _stop_all(self) -> None:
        for org_id in list(self._watches):
            await self._stop(org_id)

    async def _watch(self, org_id: UUID, watch: _Watch) -> None:
        delay = 15.0
        last_sync = 0.0
        while True:
            try:
                if time.monotonic() - last_sync >= await self._due(org_id):
                    await self._parts.sync(org_id)
                    last_sync = time.monotonic()
                if await self._idle(org_id, watch):
                    await self._parts.sync(org_id)
                    last_sync = time.monotonic()
                delay = 15.0
            except (
                AppError,
                ImapUnavailableError,
                MailboxAuthError,
                SQLAlchemyError,
                OSError,
            ) as error:
                log.warning(
                    "Наблюдение за ящиком прервано", org_id=str(org_id), error=type(error).__name__
                )
                await asyncio.sleep(delay)
                delay = min(delay * 2, BACKOFF_MAX)

    async def _due(self, org_id: UUID) -> float:
        return WATCHED_SYNC if await self._parts.watched(org_id) else QUIET_SYNC

    async def _idle(self, org_id: UUID, watch: _Watch) -> bool:
        key = await self._parts.gate.key(org_id)
        client = ImapClient(key.imap)

        def wait(session: ImapSession) -> bool:
            watch.sessions.append(session)
            try:
                session.select("INBOX")
                return session.idle(IDLE_SECONDS)
            finally:
                watch.sessions.remove(session)

        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._threads, client.run_blocking, wait)
