"""Tasks' tables: the `task` resource obeys the access rules; the database keeps the rules."""

import uuid
from collections.abc import Mapping
from datetime import UTC, datetime

import psycopg
import pytest
from psycopg import sql
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.tasks.infrastructure.board_records import BoardRecord
from gorbusha.features.tasks.infrastructure.task_records import TASK_RESOURCE, TaskRecord
from gorbusha.features.workspaces.application.account_policy import AccountAccessPolicy
from gorbusha.features.workspaces.contracts import Viewer
from tests.harness.connections import Connection, fetch_value
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot
from tests.support.isolation import assert_isolated

TASK_COLUMNS = {"title": "Отправить договор", "source": "manual"}


async def readable_tasks(db: DatabaseAccess, viewer: Viewer) -> set[uuid.UUID]:
    scope = TenancyScope(viewer.user_id)
    async with db.transactions.begin(scope, read_only=True) as session:
        query = select(TaskRecord.id).where(AccountAccessPolicy().readable(TASK_RESOURCE, viewer))
        return set(await session.scalars(query))


@pytest.mark.isolation(resource="task")
async def test_the_tasks_a_person_sees_obey_the_access_rules(
    db: DatabaseAccess,
    run_slot: RunSlot,
) -> None:
    async def path(viewer: Viewer) -> set[uuid.UUID]:
        return await readable_tasks(db, viewer)

    await assert_isolated(run_slot.claimed.connection, TASK_RESOURCE, path, TASK_COLUMNS)


async def _board_with_columns(connection: Connection, user_id: uuid.UUID) -> list[uuid.UUID]:
    board, todo, done = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    await connection.execute(
        "INSERT INTO boards (id, user_id, name, icon) VALUES (%s, %s, 'Работа', 'briefcase')",
        (board, user_id),
    )
    await connection.execute(
        "INSERT INTO board_columns (id, board_id, user_id, title, kind, position)"
        " VALUES (%s, %s, %s, 'К работе', 'todo', 0), (%s, %s, %s, 'Готово', 'done', 1)",
        (todo, board, user_id, done, board, user_id),
    )
    return [board, todo, done]


async def _task(
    connection: Connection, user_id: uuid.UUID, fields: Mapping[str, object] | None = None
) -> uuid.UUID:
    """A task of the person written by the tables' owner, with these columns besides."""
    task = uuid.uuid4()
    values = {"id": task, "user_id": user_id, "title": "Позвонить", **(fields or {})}
    statement = sql.SQL("INSERT INTO tasks ({}) VALUES ({})").format(
        sql.SQL(", ").join(sql.Identifier(name) for name in values),
        sql.SQL(", ").join(sql.Placeholder() for _ in values),
    )
    await connection.execute(statement, tuple(values.values()))
    return task


@pytest.mark.parametrize(
    "fields",
    [
        {"status": "done"},
        {"completed_at": datetime.now(UTC)},
        {"assignee_user_id": uuid.uuid4()},
        {"project_id": uuid.uuid4()},
        {"source": "meeting"},
        {"source_meeting_id": uuid.uuid4()},
        {"priority": "urgent"},
        {"assignee_name": ""},
        {"title": "я" * 201},
    ],
)
async def test_the_database_refuses_a_task_breaking_its_rules(
    run_slot: RunSlot, fields: dict[str, object]
) -> None:
    connection = run_slot.claimed.connection

    with pytest.raises(psycopg.errors.CheckViolation):
        await _task(connection, uuid.uuid4(), fields)


async def test_one_task_per_action_item_of_a_meeting(run_slot: RunSlot) -> None:
    connection = run_slot.claimed.connection
    owner, meeting, finding = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    fields = {"source": "meeting", "source_meeting_id": meeting, "source_finding_id": finding}
    await _task(connection, owner, fields)

    with pytest.raises(psycopg.errors.UniqueViolation):
        await _task(connection, owner, fields)


async def test_a_card_sits_in_a_column_of_its_own_board(run_slot: RunSlot) -> None:
    connection = run_slot.claimed.connection
    person = uuid.uuid4()
    board, todo, _ = await _board_with_columns(connection, person)
    _, other_todo, _ = await _board_with_columns(connection, person)
    task = await _task(connection, person)
    placement = (
        "INSERT INTO task_placements (user_id, task_id, board_id, column_id, rank)"
        " VALUES (%s, %s, %s, %s, 'V')"
    )
    await connection.execute(placement, (person, task, board, todo))

    stray = await _task(connection, person)
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        await connection.execute(placement, (person, stray, board, other_todo))
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        await connection.execute("DELETE FROM board_columns WHERE id = %s", (todo,))
    await connection.execute("DELETE FROM boards WHERE id = %s", (board,))
    assert await _count(connection, "task_placements", person) == 0
    assert await _count(connection, "board_columns", person) == 2


async def test_two_cards_of_a_column_never_share_a_place_at_commit(run_slot: RunSlot) -> None:
    connection = run_slot.claimed.connection
    person = uuid.uuid4()
    board, todo, _ = await _board_with_columns(connection, person)
    first, second = await _task(connection, person), await _task(connection, person)
    placement = (
        "INSERT INTO task_placements (user_id, task_id, board_id, column_id, rank)"
        " VALUES (%s, %s, %s, %s, %s)"
    )

    async def both_at_one_place() -> None:
        async with connection.transaction():
            await connection.execute(placement, (person, first, board, todo, "V"))
            # Внутри транзакции ключи могут совпасть: перераскладка пишет колонку целиком.
            await connection.execute(placement, (person, second, board, todo, "V"))

    with pytest.raises(psycopg.errors.UniqueViolation):
        await both_at_one_place()
    with pytest.raises(psycopg.errors.CheckViolation):
        await connection.execute(placement, (person, first, board, todo, "V0"))


async def test_a_person_never_reads_or_writes_anothers_board(db: DatabaseAccess) -> None:
    owner, other = uuid.uuid4(), uuid.uuid4()
    board = BoardRecord(id=uuid.uuid4(), user_id=owner, name="Дом", icon="home")
    async with db.transactions.begin(TenancyScope(owner)) as session:
        session.add(board)
    async with db.transactions.begin(TenancyScope(other), read_only=True) as session:
        assert (await session.scalars(select(BoardRecord.id))).all() == []

    with pytest.raises(DBAPIError, match="row-level security"):
        async with db.transactions.begin(TenancyScope(other)) as session:
            session.add(BoardRecord(id=uuid.uuid4(), user_id=owner, name="Чужая", icon="home"))


async def _count(connection: Connection, table: str, person: uuid.UUID) -> int:
    query = sql.SQL("SELECT count(*) FROM {} WHERE user_id = %s").format(sql.Identifier(table))
    value = await fetch_value(connection, query, (person,))
    assert isinstance(value, int)
    return value
