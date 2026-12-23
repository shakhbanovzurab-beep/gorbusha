"""What a board read sets right before it answers (tasks plan §3.5 flow 2, TK-D4; §3.14).

A card whose task's status left its column's kind — the task was ticked in a workspace, in
Today, by Leo — goes to the top of the first column of its status. The incoming board takes
the open tasks that came to its person or that they made and that sit on none of their
boards, on top of the first column of their status, once: no open task stays off every board
(the owner's rule of 2026-10-28), a task sits on at most one of a person's boards, and its
stopwatch starts if the board starts it on arrival (§3.9). Both happen in the read's
transaction under the board's lock and raise its revision, so the order the person sees
next stays; realigning a card never acts on its stopwatch.
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import ColumnElement, and_, exists, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.tasks.application.board_access import incoming_board
from gorbusha.features.tasks.application.clock_rules import board_automations, start_landed
from gorbusha.features.tasks.application.placements import CardSpot, board_columns, put_on_top
from gorbusha.features.tasks.domain.boards import BOARD_OPEN_CARDS_MAX
from gorbusha.features.tasks.domain.clocks import starts_on_arrival
from gorbusha.features.tasks.domain.placement import BoardColumn, first_column_of, spot_for
from gorbusha.features.tasks.domain.tasks import TaskStatus
from gorbusha.features.tasks.infrastructure.board_records import BoardRecord, TaskPlacementRecord
from gorbusha.features.tasks.infrastructure.task_records import TaskRecord

PLACED = TaskPlacementRecord


def waiting_for(viewer: UUID, account_id: UUID | None = None) -> ColumnElement[bool]:
    """Open tasks that came to the person or that they made, on none of their boards."""
    on_my_boards = PLACED.task_id == TaskRecord.id
    if account_id is not None:
        on_my_boards = and_(
            on_my_boards, or_(PLACED.user_id == viewer, PLACED.org_id == account_id)
        )
    else:
        on_my_boards = and_(on_my_boards, PLACED.user_id == viewer)
    return and_(
        TaskRecord.status != TaskStatus.DONE.value,
        or_(
            and_(TaskRecord.org_id.is_not(None), TaskRecord.assignee_user_id == viewer),
            and_(TaskRecord.org_id.is_(None), TaskRecord.user_id == viewer),
        ),
        ~exists().where(on_my_boards),
    )


type Sitting = Sequence[tuple[UUID, UUID, TaskStatus]]


@dataclass(frozen=True, slots=True)
class Landing:
    """The board to set right: whether incoming work lands on it, what may be read, and when."""

    board_id: UUID
    incoming: bool
    readable: ColumnElement[bool]
    now: datetime
    account_id: UUID | None = None


async def reconcile(
    session: AsyncSession,
    viewer: UUID,
    landing: Landing,
    known: tuple[Sequence[BoardColumn], Sitting] | None = None,
) -> bool:
    """Align the board's cards with their statuses and land what waits on the incoming board;
    whether anything moved. The caller holds the board's lock; `known` are the columns and the
    cards with their statuses when the caller has just read them."""
    board_id, readable, now = landing.board_id, landing.readable, landing.now
    columns, sitting = (
        known if known is not None else await _read(session, viewer, board_id, readable)
    )
    tops: defaultdict[UUID, list[UUID]] = defaultdict(list)
    for task_id, column_id, status in sitting:
        spot = spot_for(status, columns, column_id)
        if spot.to_top:
            tops[spot.column_id].append(task_id)
    landed: list[tuple[UUID, UUID]] = []
    if landing.incoming:
        waiting = await session.execute(
            select(TaskRecord.id, TaskRecord.status)
            .where(readable, waiting_for(viewer, landing.account_id))
            .order_by(TaskRecord.created_at.desc(), TaskRecord.id)
            .limit(BOARD_OPEN_CARDS_MAX)
        )
        for task_id, kind in waiting:
            target = first_column_of(columns, TaskStatus(kind))
            if target is not None:
                tops[target.column_id].append(task_id)
                landed.append((task_id, target.column_id))
    for column_id, task_ids in tops.items():
        await put_on_top(session, viewer, CardSpot(board_id, column_id, 0), task_ids, now)
    if landed and starts_on_arrival(await board_automations(session, board_id), done=False):
        await start_landed(session, landed, now)
    if tops:
        await session.execute(
            update(BoardRecord)
            .where(BoardRecord.id == board_id)
            .values(revision=BoardRecord.revision + 1, updated_at=now)
        )
    return bool(tops)


async def _read(
    session: AsyncSession, viewer: UUID, board_id: UUID, readable: ColumnElement[bool]
) -> tuple[list[BoardColumn], list[tuple[UUID, UUID, TaskStatus]]]:
    columns = await board_columns(session, board_id)
    rows = await session.execute(
        select(PLACED.task_id, PLACED.column_id, TaskRecord.status)
        .join(TaskRecord, TaskRecord.id == PLACED.task_id)
        .where(PLACED.board_id == board_id, readable)
    )
    return columns, [
        (task_id, column_id, TaskStatus(status)) for task_id, column_id, status in rows
    ]


async def landing_spots(
    session: AsyncSession,
    viewer: UUID,
    task_ids: Sequence[UUID],
    readable: ColumnElement[bool],
    account_id: UUID | None = None,
) -> dict[UUID, tuple[UUID, UUID]]:
    """Where the next read of the incoming board puts each of these tasks that waits for it:
    the board and the first column of the task's status."""
    if not task_ids:
        return {}
    board_id = await incoming_board(session, viewer, account_id)
    if board_id is None:
        return {}
    columns = await board_columns(session, board_id)
    waiting = await session.execute(
        select(TaskRecord.id, TaskRecord.status).where(
            TaskRecord.id.in_(task_ids), readable, waiting_for(viewer, account_id)
        )
    )
    spots = {}
    for task_id, kind in waiting:
        column = first_column_of(columns, TaskStatus(kind))
        if column is not None:
            spots[task_id] = (board_id, column.column_id)
    return spots
