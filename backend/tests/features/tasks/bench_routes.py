"""The task routes the bench serves, every service on one clock the test may set (§3.9)."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.idempotency.ledger import EffectLedger
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.tasks.application.attachments import Attachments
from gorbusha.features.tasks.application.board_reads import BoardReads
from gorbusha.features.tasks.application.board_stickers import BoardStickers
from gorbusha.features.tasks.application.boards import BoardWrites
from gorbusha.features.tasks.application.cards import Cards
from gorbusha.features.tasks.application.clocks import Clocks
from gorbusha.features.tasks.application.columns import Columns
from gorbusha.features.tasks.application.comments import Comments
from gorbusha.features.tasks.application.stickers import Stickers
from gorbusha.features.tasks.application.subtasks import Subtasks
from gorbusha.features.tasks.application.task_edits import TaskEdits
from gorbusha.features.tasks.application.task_reads import TaskReads
from gorbusha.features.tasks.application.task_writes import TaskWrites
from gorbusha.features.tasks.application.values import Values
from gorbusha.features.tasks.channels.http.attachments import build_attachments_router
from gorbusha.features.tasks.channels.http.board_parts import build_board_parts_router
from gorbusha.features.tasks.channels.http.boards import build_boards_router
from gorbusha.features.tasks.channels.http.clocks import build_clocks_router
from gorbusha.features.tasks.channels.http.stickers import (
    build_stickers_router,
    build_values_router,
)
from gorbusha.features.tasks.channels.http.tasks import build_tasks_router
from gorbusha.features.tasks.channels.http.threads import build_threads_router


@dataclass
class TestClock:
    """The services' clock: the real one until the test sets a moment, then that moment."""

    moment: datetime | None = None

    def __call__(self) -> datetime:
        return datetime.now(UTC) if self.moment is None else self.moment

    def at(self, moment: datetime) -> None:
        """Hold the clock at a moment."""
        self.moment = moment

    def later(self, minutes: int) -> None:
        """Move the held clock on."""
        self.moment = self() + timedelta(minutes=minutes)


def task_routers(
    transactions: Transactions,
    ports: PortDirectory,
    events: tuple[EventOutbox, EffectLedger],
    clock: TestClock,
) -> tuple[APIRouter, ...]:
    """Every route of tasks over the slot's database, its services on the test's clock."""
    outbox, effects = events
    edits = TaskEdits(transactions, ports, outbox, clock)
    services = (
        TaskReads(transactions, ports),
        TaskWrites(transactions, ports, events, clock),
        edits,
    )
    threads = (Subtasks(transactions, ports, clock), Comments(transactions, ports, effects, clock))
    boards = (
        BoardReads(transactions, ports, clock),
        BoardWrites(transactions, ports, outbox, clock),
    )
    cards = Cards(transactions, ports, (services[1], edits), clock)
    return (
        build_tasks_router(services, transactions, ports),
        build_threads_router(threads, ports),
        build_attachments_router(Attachments(transactions, ports, clock), ports),
        build_boards_router(boards, transactions, ports),
        build_board_parts_router((Columns(transactions, clock), cards), transactions, ports),
        build_stickers_router(
            (Stickers(transactions, clock), BoardStickers(transactions, clock)),
            transactions,
            ports,
        ),
        build_values_router(Values(transactions, ports, clock), transactions, ports),
        build_clocks_router(Clocks(transactions, ports, clock), ports),
    )
