"""Leo's `boards` toolset in an account's thread acts on the account's shared boards (G8.2)."""

import uuid
from datetime import UTC, datetime, timedelta

from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.tasks.channels.agent_board_specs import (
    AddColumn,
    BoardRef,
    CreateBoard,
    NoArguments,
    UpdateBoard,
)
from gorbusha.features.tasks.domain.tasks import TaskStatus
from tests.features.tasks.task_bench import TaskBench
from tests.features.tasks.test_agent_boards import planned, refused, tools


def within(who: uuid.UUID, org: uuid.UUID | None) -> ToolContext:
    """A call of the person's run in the account's thread, or in a personal one."""
    deadline = datetime.now(UTC) + timedelta(seconds=30)
    return ToolContext(TenancyScope(who, org), uuid.uuid4(), deadline)


async def test_a_member_works_with_the_accounts_board_through_leo(task_bench: TaskBench) -> None:
    owner, mate, org = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    await task_bench.workspace(org, owner, mate)
    boards, columns = tools(task_bench)
    ours, theirs = within(owner, org), within(mate, org)
    plan = planned(await boards.plan_create(CreateBoard(name="Отдел"), ours))
    made = await boards.create(plan, ours, "item-1")
    assert made.output is not None
    board_id = made.output.board_id

    rename = planned(await boards.plan_update(UpdateBoard(board_id=board_id, name="Склад"), theirs))
    renamed = await boards.update(rename, theirs, "item-2")
    column = AddColumn(board_id=board_id, title="Проверка", kind=TaskStatus.IN_PROGRESS)
    added = await columns.add(planned(await columns.plan_add(column, theirs)), theirs, "item-3")
    listed = await boards.listed(NoArguments(), theirs)
    outside = refused(await boards.plan_delete(BoardRef(board_id=board_id), within(mate, None)))
    removal = planned(await boards.plan_delete(BoardRef(board_id=board_id), ours))
    removed = await boards.delete(removal, ours, "item-4")
    left = await boards.listed(NoArguments(), theirs)

    assert renamed.output is not None
    assert added.output is not None
    assert listed.output is not None
    assert [line.name for line in listed.output.boards] == ["Склад"]
    assert outside[0] is ToolErrorCode.NOT_FOUND
    assert removed.output is not None
    assert left.output is not None
    assert left.output.boards == []
