"""What every write of tasks shares: its space, its checks and what it touches besides the row.

Row-level security writes a workspace's rows only in a transaction scoped to it, so a write
first finds the space of the readable tasks it names, then opens its transaction there and
reads them again under lock. A personal task on an account board is written in that board's
account: its placement and the board's revision are the account's rows. An assignee must be
an active member of the task's workspace and a project one of its projects. A person's change
to a meeting's task touches the meeting's set, so later revisions of its notes leave it be
(TK-D3); a change the reader's board shows raises that board's revision, as the cabinet's
mocks do.
"""

from collections.abc import Collection
from datetime import datetime
from http import HTTPStatus
from typing import Final
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import Principal
from gorbusha.features.tasks.contracts import TaskNotFoundError
from gorbusha.features.tasks.domain.tasks import TaskRuleError
from gorbusha.features.tasks.infrastructure.board_records import BoardRecord, TaskPlacementRecord
from gorbusha.features.tasks.infrastructure.task_records import (
    TASK_RESOURCE,
    MeetingTaskSetRecord,
    TaskRecord,
)
from gorbusha.features.workspaces.contracts import (
    ACCESS_POLICY,
    MEMBERSHIP_READER,
    WORKSPACE_READER,
    Viewer,
)

INVALID: Final = "validation_error"


def rule_failure(error: TaskRuleError) -> AppError:
    """A broken rule of tasks as the API answers it."""
    return AppError(error.code, HTTPStatus.UNPROCESSABLE_CONTENT)


def invalid() -> AppError:
    """A request the contract refuses as a whole."""
    return AppError(INVALID, HTTPStatus.UNPROCESSABLE_CONTENT)


class Scoping:
    """Finds the space of tasks and checks what a write names."""

    def __init__(self, transactions: Transactions, ports: PortDirectory) -> None:
        self._transactions = transactions
        self._ports = ports

    async def spaces_of(self, principal: Principal, task_ids: Collection[UUID]) -> set[UUID | None]:
        """The spaces a write of the named tasks needs, all of which the person must read: the
        task's workspace, else the account of the board it sits on; 404 otherwise."""
        readable = self._ports.get(ACCESS_POLICY).readable(TASK_RESOURCE, Viewer(principal.user_id))
        board_account = (
            select(TaskPlacementRecord.org_id)
            .where(
                TaskPlacementRecord.task_id == TaskRecord.id,
                TaskPlacementRecord.org_id.is_not(None),
            )
            .limit(1)
            .scalar_subquery()
        )
        space = func.coalesce(TaskRecord.org_id, board_account)
        async with self._transactions.begin(principal.scope(), read_only=True) as session:
            rows = (
                await session.execute(
                    select(TaskRecord.id, space).where(TaskRecord.id.in_(list(task_ids)), readable)
                )
            ).all()
        if len(rows) != len(set(task_ids)):
            raise TaskNotFoundError
        return {org_id for _, org_id in rows}

    async def space_of(self, principal: Principal, task_id: UUID) -> TenancyScope:
        """The scope a write of one task opens its transaction in: its space, else the account
        the person acts in, whose boards a personal task may be moved to."""
        (org_id,) = await self.spaces_of(principal, [task_id])
        return scope_in(principal, org_id or principal.account_id)

    async def check_member(
        self, session: AsyncSession, org_id: UUID | None, user_id: UUID | None
    ) -> None:
        """An assignee is an active member of the task's workspace; 422 otherwise."""
        if user_id is None:
            return
        if org_id is None:
            raise invalid()
        members = await self._ports.get(MEMBERSHIP_READER).members(session, org_id, [user_id])
        if user_id not in members:
            raise invalid()

    async def check_project(
        self, session: AsyncSession, org_id: UUID | None, project_id: UUID | None
    ) -> None:
        """A project is one of the task's workspace's; 422 otherwise."""
        if project_id is None:
            return
        if org_id is None:
            raise invalid()
        found = await self._ports.get(WORKSPACE_READER).projects(session, org_id, [project_id])
        if project_id not in found:
            raise invalid()


async def lock_boards_of(session: AsyncSession, viewer: UUID, task_ids: Collection[UUID]) -> None:
    """Lock the reader's boards where these tasks sit, before the tasks' rows.

    Every write takes a board before its tasks — a card's move takes its board, then the
    task; a change of the task raises that board's revision — so the two never wait on each
    other in a circle. Boards go in the order of their ids.
    """
    boards = select(TaskPlacementRecord.board_id).where(
        TaskPlacementRecord.task_id.in_(list(task_ids))
    )
    await session.execute(
        select(BoardRecord.id)
        .where(BoardRecord.id.in_(boards))
        .order_by(BoardRecord.id)
        .with_for_update()
    )


async def locked_task(
    session: AsyncSession, ports: PortDirectory, viewer: UUID, task_id: UUID, *, lock: bool = True
) -> TaskRecord:
    """The task the viewer may read, its row locked for the write unless told not to — after
    the reader's board it sits on (`lock_boards_of`); 404."""
    readable = ports.get(ACCESS_POLICY).readable(TASK_RESOURCE, Viewer(viewer))
    statement = select(TaskRecord).where(TaskRecord.id == task_id, readable)
    if lock:
        await lock_boards_of(session, viewer, [task_id])
    record = await session.scalar(statement.with_for_update() if lock else statement)
    if record is None:
        raise TaskNotFoundError
    return record


def scope_in(principal: Principal, org_id: UUID | None) -> TenancyScope:
    """The person's scope, narrowed to a workspace when the write is one of its tasks."""
    return TenancyScope(user_id=principal.user_id, org_id=org_id)


async def touch_sets(session: AsyncSession, meeting_ids: Collection[UUID], now: datetime) -> None:
    """A person changed tasks of these meetings: later revisions leave their sets be."""
    if not meeting_ids:
        return
    await session.execute(
        update(MeetingTaskSetRecord)
        .where(
            MeetingTaskSetRecord.meeting_id.in_(list(meeting_ids)),
            MeetingTaskSetRecord.touched_at.is_(None),
        )
        .values(touched_at=now, updated_at=now)
    )


async def raise_revisions(
    session: AsyncSession, viewer: UUID, task_ids: Collection[UUID], now: datetime
) -> None:
    """Raise the revision of each of the reader's boards where these tasks sit."""
    if not task_ids:
        return
    boards = select(TaskPlacementRecord.board_id).where(
        TaskPlacementRecord.task_id.in_(list(task_ids))
    )
    await session.execute(
        update(BoardRecord)
        .where(BoardRecord.id.in_(boards))
        .values(revision=BoardRecord.revision + 1, updated_at=now)
    )


async def task_changed(
    session: AsyncSession, viewer: UUID, task: TaskRecord, now: datetime
) -> None:
    """A person changed what hangs on the task — its checklist, its files: its change time
    moves, a meeting's set is touched and the reader's board's revision goes up."""
    task.updated_at = now
    await session.flush()
    if task.source_meeting_id is not None:
        await touch_sets(session, [task.source_meeting_id], now)
    await raise_revisions(session, viewer, [task.id], now)
