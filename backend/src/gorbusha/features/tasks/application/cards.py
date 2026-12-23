"""A board's cards: a new task or a copy where it is put, and a card moved or edited
(tasks plan §3.3, §3.5 flow 3, §3.9, §3.14).

Writes take the board's lock. A new card is a hand-made task in its column's status — the
account's on an account board, so every member sees it, and personal on a personal one —
its stopwatch started if the board starts it on arrival; a board shows 1 000 open
cards at most, so only a done column takes more. A copy of a card of the board takes its
words, priority, dates, schedule, assignee name, values and checklist unticked, never its
cover, comments, Leo's marks, timer, plan or fact; a task of another space is not copied. A moved
card takes its new column's kind as its status, with that change's events and rules, and
its stopwatch follows as the board's automations say; its title and priority change as the
task's own patch changes them. A card's transaction is opened in its task's space, as
row-level security writes a workspace's rows only there.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import Principal
from gorbusha.features.tasks.application import clock_rules
from gorbusha.features.tasks.application.board_access import owned_board
from gorbusha.features.tasks.application.boards import board_failure
from gorbusha.features.tasks.application.placements import (
    CardSpot,
    board_columns,
    column_kind,
    place,
)
from gorbusha.features.tasks.application.recurring import copy_checklist
from gorbusha.features.tasks.application.scoping import (
    Scoping,
    locked_task,
    raise_revisions,
    rule_failure,
)
from gorbusha.features.tasks.application.task_drafts import NewTask
from gorbusha.features.tasks.application.task_edits import Edit, TaskEdits
from gorbusha.features.tasks.application.task_reads import TaskReads
from gorbusha.features.tasks.application.task_writes import TaskWrites
from gorbusha.features.tasks.application.views import TaskView
from gorbusha.features.tasks.contracts import TaskNotFoundError
from gorbusha.features.tasks.domain.boards import BoardRuleError, check_card_room
from gorbusha.features.tasks.domain.changes import UNSET, TaskChange, Unset
from gorbusha.features.tasks.domain.placement import spot_for, status_after_move
from gorbusha.features.tasks.domain.recurrence import recurrence_of
from gorbusha.features.tasks.domain.tasks import (
    Assignee,
    Priority,
    TaskRuleError,
    TaskStatus,
    checked_title,
)
from gorbusha.features.tasks.infrastructure.board_records import BoardRecord, TaskPlacementRecord
from gorbusha.features.tasks.infrastructure.sticker_records import TaskStickerValueRecord
from gorbusha.features.tasks.infrastructure.task_records import TaskRecord

PLACED = TaskPlacementRecord


@dataclass(frozen=True, slots=True)
class NewCard:
    """A card to put on a board: its title, column and position, maybe a copy of a card."""

    title: str
    column_id: UUID
    position: int
    copy_of: UUID | None = None


@dataclass(frozen=True, slots=True)
class CardChange:
    """What a card's change sets: its title, its priority (`priority_sent`: `null` clears),
    and a move to a column and a position, which go together."""

    title: str | None = None
    priority: Priority | None = None
    priority_sent: bool = False
    move: tuple[UUID, int] | None = None


class Cards:
    """Puts, moves and edits the cards of the person's boards."""

    def __init__(
        self,
        transactions: Transactions,
        ports: PortDirectory,
        writers: tuple[TaskWrites, TaskEdits],
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._writes, self._edits = writers
        self._clock = clock
        self._reads = TaskReads(transactions, ports)
        self._scoping = Scoping(transactions, ports)

    async def create(self, principal: Principal, board_id: UUID, new: NewCard) -> TaskView:
        """A new card where it is put."""
        try:
            title = checked_title(new.title)
        except TaskRuleError as error:
            raise rule_failure(error) from error
        viewer, now = principal.user_id, self._clock()
        async with self._transactions.begin(principal.scope()) as session:
            board = await owned_board(
                session, viewer, board_id, account_id=principal.account_id, lock=True
            )
            kind = await column_kind(session, board_id, new.column_id)
            if kind is not TaskStatus.DONE:
                await _room(session, board_id)
            source = (
                None
                if new.copy_of is None
                else await self._source(session, viewer, board, new.copy_of)
            )
            draft = _draft(title, kind, source, board.org_id)
            task_id = await self._writes.make(session, principal, draft)
            made = await session.get_one(TaskRecord, task_id)
            if source is not None:
                await copy_checklist(session, source.id, made, now)
                await _copy_values(session, source.id, made, now)
            await place(
                session, viewer, task_id, CardSpot(board_id, new.column_id, new.position), now
            )
            await clock_rules.arrived(session, made, (board_id, new.column_id), now)
            # Другая вкладка или устройство увидят новую карточку только по выросшей ревизии.
            await raise_revisions(session, viewer, [task_id], now)
            view = await self._reads.view(session, viewer, task_id)
        return await self._reads.signed(principal, view)

    async def change(
        self, principal: Principal, board_id: UUID, task_id: UUID, change: CardChange
    ) -> TaskView:
        """The card after its move or edit."""
        viewer, now = principal.user_id, self._clock()
        scope = await self._scoping.space_of(principal, task_id)
        async with self._transactions.begin(scope) as session:
            await owned_board(session, viewer, board_id, account_id=principal.account_id, lock=True)
            placed = await session.scalar(
                select(PLACED).where(PLACED.board_id == board_id, PLACED.task_id == task_id)
            )
            if placed is None:
                raise TaskNotFoundError
            record = await locked_task(session, self._ports, viewer, task_id)
            before = TaskStatus(record.status)
            status: TaskStatus | Unset = UNSET
            if change.move is not None:
                kind = await column_kind(session, board_id, change.move[0])
                moved = status_after_move(before, kind)
                status = UNSET if moved is before else moved
            edit = TaskChange(
                title=UNSET if change.title is None else change.title,
                priority=change.priority if change.priority_sent else UNSET,
                status=status,
            )
            moving = change.move is not None
            await self._edits.apply(session, viewer, record, Edit(change=edit, moving=moving))
            if change.move is not None:
                # Откуда: где карточка показана для прежнего статуса — так её поставит чтение.
                columns = await board_columns(session, board_id)
                source = spot_for(before, columns, placed.column_id).column_id
                spot = CardSpot(board_id, change.move[0], change.move[1])
                await place(session, viewer, task_id, spot, now)
                await clock_rules.moved(session, record, (board_id, source, spot.column_id), now)
            view = await self._reads.view(session, viewer, task_id)
        return await self._reads.signed(principal, view)

    async def _source(
        self, session: AsyncSession, viewer: UUID, board: BoardRecord, task_id: UUID
    ) -> TaskRecord:
        """The card to copy: on this board, and the person's own or the board's account's."""
        placed = await session.scalar(
            select(PLACED).where(PLACED.board_id == board.id, PLACED.task_id == task_id)
        )
        if placed is None:
            raise TaskNotFoundError
        source = await locked_task(session, self._ports, viewer, task_id, lock=False)
        if source.org_id not in {None, board.org_id}:
            raise AppError("workspace_task_copy", HTTPStatus.CONFLICT)
        return source


def _draft(
    title: str, kind: TaskStatus, source: TaskRecord | None, account_id: UUID | None
) -> NewTask:
    """The new card's task in the board's space; a name as written stays on personal tasks."""
    if source is None:
        return NewTask(title=title, status=kind, workspace_id=account_id)
    who = (
        Assignee(name=source.assignee_name)
        if account_id is None
        else Assignee(user_id=source.assignee_user_id)
    )
    return NewTask(
        title=title, description=source.description, status=kind,
        priority=Priority(source.priority) if source.priority else None,
        starts_on=source.starts_on, due_on=source.due_on,
        recurrence=recurrence_of(source.recurrence) if source.recurrence else None,
        assignee=who, workspace_id=account_id,
    )  # fmt: skip


async def _room(session: AsyncSession, board_id: UUID) -> None:
    """A board shows 1 000 open cards at most."""
    open_cards = await session.scalar(
        select(func.count())
        .select_from(PLACED)
        .join(TaskRecord, TaskRecord.id == PLACED.task_id)
        .where(PLACED.board_id == board_id, TaskRecord.status != TaskStatus.DONE.value)
    )
    try:
        check_card_room(open_cards or 0)
    except BoardRuleError as error:
        raise board_failure(error) from error


async def _copy_values(
    session: AsyncSession, source_id: UUID, copy: TaskRecord, now: datetime
) -> None:
    """The source card's values on its copy."""
    values = TaskStickerValueRecord
    rows = await session.execute(
        select(values.sticker_id, values.state_id, values.number, values.text).where(
            values.task_id == source_id
        )
    )
    session.add_all(
        values(
            id=new_id(), task_id=copy.id, sticker_id=sticker_id, user_id=copy.user_id,
            org_id=copy.org_id, state_id=state_id, number=number, text=text, updated_at=now,
        )
        for sticker_id, state_id, number, text in rows
    )  # fmt: skip
