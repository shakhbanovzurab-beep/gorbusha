"""Leo's task writes on an account's board: its members, its columns and its limits (step 8)."""

import uuid
from typing import cast

from sqlalchemy import select

from gorbusha.core.agent_tools.results import PlannedEffect, ToolErrorCode
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.tasks.channels.agent_write_tools import CreateTasks, MoveTask
from gorbusha.features.tasks.infrastructure.board_records import TaskPlacementRecord
from tests.features.tasks.task_bench import TaskBench
from tests.features.tasks.write_bench import context, planned, rows, writes


async def test_a_workspace_batch_names_only_its_members(task_bench: TaskBench) -> None:
    me, org = uuid.uuid4(), uuid.uuid4()
    await task_bench.workspace(org, me)
    stranger = str(uuid.uuid4())
    args = CreateTasks.model_validate(
        {"tasks": [{"title": "Кому-то", "assignee_id": stranger}], "workspace_id": str(org)}
    )
    outside = CreateTasks.model_validate(
        {"tasks": [{"title": "Чужое"}], "workspace_id": str(uuid.uuid4())}
    )

    refused = await writes(task_bench).creates.plan(args, context(me))
    elsewhere = await writes(task_bench).creates.plan(outside, context(me))

    assert not isinstance(refused, PlannedEffect)
    assert refused.code is ToolErrorCode.INVALID_ARGUMENTS
    assert not isinstance(elsewhere, PlannedEffect)
    assert elsewhere.code is ToolErrorCode.NOT_FOUND


async def test_an_account_board_brings_its_workspace_into_the_batch(task_bench: TaskBench) -> None:
    """A personal call on an account board makes a workspace task in that account's scope."""
    me, org = uuid.uuid4(), uuid.uuid4()
    await task_bench.workspace(org, me)
    board = await task_bench.board(me, org=org)
    args = CreateTasks.model_validate(
        {"tasks": [{"title": "Задача на аккаунтной доске"}], "board_id": str(board[0])}
    )
    tools = writes(task_bench)

    plan = planned(await tools.creates.plan(args, context(me)))
    assert plan.org_id == org
    assert plan.data["workspace_id"] == str(org)
    tasks = cast(list[dict[str, str]], plan.data["tasks"])
    assert tasks[0]["column_id"] == str(board[1])

    result = await tools.creates.execute(plan, context(me), "account-item-1")

    assert result.output is not None
    made = await rows(task_bench, me, org)
    (task,) = made
    assert (task.org_id, task.title) == (org, "Задача на аккаунтной доске")
    async with task_bench.db.transactions.begin(TenancyScope(me, org), read_only=True) as session:
        placement = await session.scalar(
            select(TaskPlacementRecord).where(TaskPlacementRecord.task_id == task.id)
        )
    assert placement is not None
    assert (placement.org_id, placement.board_id, placement.column_id) == (
        org,
        board[0],
        board[1],
    )

    move = planned(
        await tools.changes.plan_move(
            MoveTask(task_id=task.id, board_id=board[0], column_id=board[2]), context(me)
        )
    )
    moved = await tools.changes.execute_move(move, context(me), "account-move-1")
    assert moved.output is not None
    assert (moved.output.status, moved.output.column_id) == ("done", board[2])


async def test_a_board_and_a_column_decide_each_task_column(task_bench: TaskBench) -> None:
    """A batch may put tasks into the requested columns, and their status follows the kind."""
    me = uuid.uuid4()
    board = await task_bench.board(me, kinds=("todo", "in_progress", "done"))
    args = CreateTasks.model_validate(
        {
            "tasks": [
                {"title": "В бэклоге", "column_id": str(board[1])},
                {"title": "В работе", "column_id": str(board[2])},
                {"title": "Готово", "column_id": str(board[3])},
            ],
            "board_id": str(board[0]),
        }
    )
    tools = writes(task_bench)

    plan = planned(await tools.creates.plan(args, context(me)))
    result = await tools.creates.execute(plan, context(me), "columns-item-1")

    assert result.output is not None
    by_title = {task.title: task for task in await rows(task_bench, me)}
    assert {title: task.status for title, task in by_title.items()} == {
        "В бэклоге": "todo",
        "В работе": "in_progress",
        "Готово": "done",
    }
    async with task_bench.db.transactions.begin(TenancyScope(me), read_only=True) as s:
        placed = list(
            await s.scalars(
                select(TaskPlacementRecord).where(
                    TaskPlacementRecord.task_id.in_([task.id for task in by_title.values()])
                )
            )
        )
    by_task = {row.task_id: row for row in placed}
    assert {title: by_task[task.id].column_id for title, task in by_title.items()} == {
        "В бэклоге": board[1],
        "В работе": board[2],
        "Готово": board[3],
    }


async def test_a_foreign_workspace_is_refused_before_a_card(task_bench: TaskBench) -> None:
    me, mine, theirs = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    await task_bench.workspace(mine, me)
    await task_bench.workspace(theirs, me)
    board = await task_bench.board(me, org=mine)
    args = CreateTasks.model_validate(
        {
            "tasks": [{"title": "Не туда"}],
            "board_id": str(board[0]),
            "workspace_id": str(theirs),
        }
    )

    refused = await writes(task_bench).creates.plan(args, context(me))

    assert not isinstance(refused, PlannedEffect)
    assert (refused.code, refused.params) == (
        ToolErrorCode.INVALID_ARGUMENTS,
        {"reason": "board_scope_mismatch"},
    )
    assert await rows(task_bench, me, mine) == []
    assert await rows(task_bench, me, theirs) == []


async def test_a_board_without_a_todo_column_is_refused(task_bench: TaskBench) -> None:
    me = uuid.uuid4()
    board = await task_bench.board(me, kinds=("in_progress", "done"))
    args = CreateTasks.model_validate(
        {"tasks": [{"title": "Без колонки"}], "board_id": str(board[0])}
    )

    refused = await writes(task_bench).creates.plan(args, context(me))

    assert not isinstance(refused, PlannedEffect)
    assert (refused.code, refused.params) == (
        ToolErrorCode.INVALID_ARGUMENTS,
        {"reason": "board_column_missing"},
    )
