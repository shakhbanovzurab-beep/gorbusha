"""Tasks' part of a person's export, transfer and erasure (ADR 0045 point 7)."""

import uuid
from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import cast

from sqlalchemy import select

from gorbusha.core.account_data.handlers import AccountRef
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.files.contracts.held_objects import HELD_OBJECTS, HeldObjects
from gorbusha.features.tasks.application.account_data import TasksAccountData
from gorbusha.features.tasks.infrastructure.attachment_records import TaskAttachmentRecord
from gorbusha.features.tasks.infrastructure.board_records import (
    BoardColumnRecord,
    BoardRecord,
    TaskPlacementRecord,
    TaskSettingsRecord,
)
from gorbusha.features.tasks.infrastructure.clock_records import TaskClockSpanRecord
from gorbusha.features.tasks.infrastructure.sticker_records import (
    StickerRecord,
    StickerStateRecord,
    TaskStickerValueRecord,
)
from gorbusha.features.tasks.infrastructure.task_records import MeetingTaskSetRecord, TaskRecord
from gorbusha.features.tasks.infrastructure.thread_records import (
    TaskCommentRecord,
    TaskSubtaskRecord,
)
from tests.harness.database_access import DatabaseAccess

HELD = uuid.uuid4()
STARTED = datetime(2026, 10, 22, 9, tzinfo=UTC)


async def seed(db: DatabaseAccess, person: uuid.UUID, org: uuid.UUID) -> tuple[uuid.UUID, ...]:
    """A board with a personal and a workspace task, each with a line, a comment and an hour of
    the stopwatch, a set and the settings."""
    board, column, own, shared = (uuid.uuid4() for _ in range(4))
    async with db.transactions.begin(TenancyScope(person, org)) as session:
        session.add(
            TaskRecord(id=shared, user_id=person, org_id=org, access="organization", title="Общее")
        )
    async with db.transactions.begin(TenancyScope(person)) as session:
        session.add(BoardRecord(id=board, user_id=person, name="Работа", icon="briefcase"))
        session.add(TaskRecord(id=own, user_id=person, title="Своё", status="todo"))
        session.add(MeetingTaskSetRecord(meeting_id=uuid.uuid4(), user_id=person, revision=1))
        await session.flush()
        session.add(
            BoardColumnRecord(
                id=column, board_id=board, user_id=person, title="К работе", kind="todo", position=0
            )
        )
        await session.flush()
        for task, rank in ((own, "V"), (shared, "k")):
            session.add(
                TaskPlacementRecord(
                    user_id=person, task_id=task, board_id=board, column_id=column, rank=rank
                )
            )
        session.add(TaskSettingsRecord(user_id=person, incoming_board_id=board))
    for task, org_id in ((own, None), (shared, org)):
        async with db.transactions.begin(TenancyScope(person, org_id)) as session:
            session.add(
                TaskSubtaskRecord(
                    id=uuid.uuid4(), task_id=task, user_id=person, org_id=org_id, title="Пункт",
                    rank="V",
                )
            )  # fmt: skip
            session.add(
                TaskCommentRecord(
                    id=uuid.uuid4(), task_id=task, user_id=person, org_id=org_id,
                    author_user_id=person, body="Комментарий",
                )
            )  # fmt: skip
            session.add(
                TaskClockSpanRecord(
                    id=uuid.uuid4(), task_id=task, user_id=person, org_id=org_id,
                    column_id=column, started_at=STARTED, stopped_at=STARTED + timedelta(hours=1),
                )
            )  # fmt: skip
            if org_id is None:
                session.add(
                    TaskAttachmentRecord(
                        id=uuid.uuid4(), task_id=task, user_id=person, name="Схема.png",
                        content_type="image/png", size_bytes=8, image=True, added_by=person,
                        held_object_id=HELD,
                    )
                )  # fmt: skip
    return own, shared


@dataclass
class Released:
    """Files' held objects as the test sees them: what tasks gave back."""

    ids: list[uuid.UUID] = field(default_factory=list)

    async def release(self, session: object, held_ids: Collection[uuid.UUID]) -> tuple[str, ...]:
        """Note the ids; nothing to discard."""
        del session
        self.ids += held_ids
        return ()

    async def discard(self, keys: Collection[str]) -> None:
        """Nothing was released to discard."""
        del keys


async def test_export_and_erasure_leave_a_workspaces_tasks_with_it(db: DatabaseAccess) -> None:
    person, org = uuid.uuid4(), uuid.uuid4()
    own, shared = await seed(db, person, org)
    released = Released()
    ports = PortDirectory()
    ports.install([HELD_OBJECTS.bind(cast("HeldObjects", released))])
    handler = TasksAccountData(db.transactions, ports)
    account = AccountRef(person)

    exported = {
        item.name: b"".join([chunk async for chunk in item.chunks])
        async for item in handler.export(account)
    }
    async with db.transactions.begin(TenancyScope(person), read_only=True) as session:
        moved = set(await session.scalars(select(TaskPlacementRecord.task_id)))
        lines_moved = set(await session.scalars(select(TaskSubtaskRecord.task_id)))
    await handler.erase(account)
    await handler.erase(account)
    async with db.transactions.begin(TenancyScope(person, org)) as session:
        left = set(await session.scalars(select(TaskRecord.id)))
        comments_left = set(await session.scalars(select(TaskCommentRecord.task_id)))

    assert set(exported) == {
        "tasks.jsonl", "meeting_task_sets.jsonl", "boards.jsonl", "board_columns.jsonl",
        "task_placements.jsonl", "task_settings.jsonl", "task_subtasks.jsonl",
        "task_comments.jsonl", "task_attachments.jsonl", "stickers.jsonl", "sticker_states.jsonl",
        "board_stickers.jsonl", "task_sticker_values.jsonl", "task_clock_spans.jsonl",
    }  # fmt: skip
    assert str(own).encode() in exported["task_comments.jsonl"]
    assert str(shared).encode() not in exported["task_subtasks.jsonl"]
    assert str(own).encode() in exported["task_clock_spans.jsonl"]
    # Источник из чата — столбцы задачи: выгружаются вместе с ней (§3.10).
    assert b'"source_chat_title"' in exported["tasks.jsonl"]
    assert str(shared).encode() not in exported["task_clock_spans.jsonl"]
    assert str(own).encode() in exported["tasks.jsonl"]
    assert str(shared).encode() not in exported["tasks.jsonl"]
    assert str(shared).encode() in exported["task_placements.jsonl"]
    assert moved == {own, shared}
    assert lines_moved == {own}
    assert left == comments_left == {shared}
    assert released.ids == [HELD]
    assert await handler.remains(account) == ()


async def test_a_persons_stickers_go_with_them_and_their_values_stay_on_workspace_tasks(
    db: DatabaseAccess,
) -> None:
    person, org = uuid.uuid4(), uuid.uuid4()
    own, shared = await seed(db, person, org)
    sticker, state, number = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    async with db.transactions.begin(TenancyScope(person)) as session:
        session.add_all(
            [
                StickerRecord(id=sticker, user_id=person, kind="states", name="Тип"),
                StickerRecord(id=number, user_id=person, kind="number", name="Оценка"),
            ]
        )
        await session.flush()
        session.add(
            StickerStateRecord(
                id=state, sticker_id=sticker, user_id=person, name="Баг", color="red", position=0
            )
        )
        await session.flush()
        session.add(
            TaskStickerValueRecord(
                id=uuid.uuid4(), task_id=own, sticker_id=sticker, user_id=person, state_id=state
            )
        )
    async with db.transactions.begin(TenancyScope(person, org)) as session:
        for sticker_id, value in (
            (sticker, {"state_id": state}),
            (number, {"number": Decimal("2.50")}),
        ):
            session.add(
                TaskStickerValueRecord(
                    id=uuid.uuid4(), task_id=shared, sticker_id=sticker_id, user_id=person,
                    org_id=org, **value,
                )
            )  # fmt: skip
    ports = PortDirectory()
    ports.install([HELD_OBJECTS.bind(cast("HeldObjects", Released()))])
    handler = TasksAccountData(db.transactions, ports)

    await handler.erase(AccountRef(person))
    async with db.transactions.begin(TenancyScope(person, org)) as session:
        description = await session.scalar(
            select(TaskRecord.description).where(TaskRecord.id == shared)
        )
        kept = list(await session.scalars(select(TaskStickerValueRecord.task_id)))

    assert description is not None
    assert sorted(description.split("\n")) == ["Оценка: 2.5", "Тип: Баг"]
    assert kept == []
    assert await handler.remains(AccountRef(person)) == ()
