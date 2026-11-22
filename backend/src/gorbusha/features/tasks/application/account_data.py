"""Tasks' handler of a person's data: personal tasks, boards, stickers and what hangs on them.

The person's rows are their personal tasks with their checklists, comments, attachments
(files keeps the attachments' bytes, ADR 0064), values and stopwatch spans, the sets of
their personal meetings, their boards with columns and stickers, where tasks sit on them,
their own stickers and their settings. A workspace's task stays with the workspace, whoever
made it (nfr-16): it is neither exported nor erased with the person, and the workspace
passes it to a successor when the member goes (step 6); the person's stickers' values on it
stay as lines of its description when the stickers go (§3.15). The person's placements of a
workspace's tasks are their own rows: exported and erased with them, never copied to another
home, where those tasks are not. Erasing deletes boards, personal tasks and stickers, and
what hangs on them goes by the database's cascades; the attachments' held objects then go
back to files, so nothing of them remains; a repeat deletes nothing more.
"""

from collections.abc import AsyncIterator, Callable, Mapping
from dataclasses import replace
from typing import Final, cast
from uuid import UUID

from sqlalchemy import ColumnElement, Table, and_, delete, exists, select, text

from gorbusha.core.account_data.handlers import AccountRef, ExportFile
from gorbusha.core.account_data.spec import AccountDataSpec, TableCoverage, Treatment
from gorbusha.core.db.model_base import ModelBase
from gorbusha.core.db.person_rows import (
    PersonRows,
    copy_person_rows,
    person_digest,
    person_lines,
    tables_holding,
    whole_rows,
)
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.tasks.application.attachment_releases import AttachmentReleases
from gorbusha.features.tasks.infrastructure.attachment_records import (
    TaskAttachmentRecord,
    TaskAttachmentReleaseRecord,
)
from gorbusha.features.tasks.infrastructure.board_records import (
    BoardColumnRecord,
    BoardRecord,
    TaskPlacementRecord,
    TaskSettingsRecord,
)
from gorbusha.features.tasks.infrastructure.clock_records import TaskClockSpanRecord
from gorbusha.features.tasks.infrastructure.sticker_records import (
    BoardStickerRecord,
    StickerRecord,
    StickerStateRecord,
    TaskStickerValueRecord,
)
from gorbusha.features.tasks.infrastructure.task_records import MeetingTaskSetRecord, TaskRecord
from gorbusha.features.tasks.infrastructure.thread_records import (
    TaskCommentRecord,
    TaskSubtaskRecord,
)

OWNER: Final = "tasks"
KEEP_VALUES_SQL: Final = text("SELECT tasks_keep_sticker_values(:person)")
# В порядке ссылок: задачи и доски раньше колонок и мест, доски раньше настроек.
MODELS: Final = (
    TaskRecord,
    TaskSubtaskRecord,
    TaskCommentRecord,
    TaskAttachmentRecord,
    TaskAttachmentReleaseRecord,
    MeetingTaskSetRecord,
    BoardRecord,
    BoardColumnRecord,
    TaskPlacementRecord,
    TaskSettingsRecord,
    StickerRecord,
    StickerStateRecord,
    BoardStickerRecord,
    TaskStickerValueRecord,
    TaskClockSpanRecord,
)
PERSONAL_MODELS: Final = (
    BoardRecord,
    BoardColumnRecord,
    TaskPlacementRecord,
    TaskSettingsRecord,
    BoardStickerRecord,
)
# Строки с пространством: человеку принадлежат только личные, без `org_id`.
SPACED_MODELS: Final = (
    TaskRecord,
    TaskSubtaskRecord,
    TaskCommentRecord,
    TaskAttachmentRecord,
    TaskAttachmentReleaseRecord,
    MeetingTaskSetRecord,
    StickerRecord,
    StickerStateRecord,
    TaskStickerValueRecord,
    TaskClockSpanRecord,
)
# Очередь возврата объектов хранит одни идентификаторы и пустеет сама за такт (ADR 0064).
ACCOUNT_DATA: Final = AccountDataSpec(
    OWNER,
    tuple(
        TableCoverage(
            model.__tablename__,
            Treatment.EXPIRES if model is TaskAttachmentReleaseRecord else Treatment.ERASE,
        )
        for model in MODELS
    ),
)
KEYS: Final[Mapping[type[ModelBase], str]] = {
    MeetingTaskSetRecord: "meeting_id",
    TaskAttachmentReleaseRecord: "held_object_id",
    TaskPlacementRecord: "task_id",
    TaskSettingsRecord: "user_id",
}


def personal_tasks(user_id: UUID) -> ColumnElement[bool]:
    """The person's own tasks, not a workspace's."""
    return and_(TaskRecord.user_id == user_id, TaskRecord.org_id.is_(None))


def _personal_sets(_user_id: UUID) -> ColumnElement[bool]:
    return MeetingTaskSetRecord.org_id.is_(None)


def _personal_tasks_only(_user_id: UUID) -> ColumnElement[bool]:
    return TaskRecord.org_id.is_(None)


type Spaced = (
    type[TaskSubtaskRecord]
    | type[TaskCommentRecord]
    | type[TaskAttachmentRecord]
    | type[TaskAttachmentReleaseRecord]
    | type[StickerRecord]
    | type[StickerStateRecord]
    | type[TaskStickerValueRecord]
    | type[TaskClockSpanRecord]
)


def _of_personal_tasks(model: Spaced) -> Callable[[UUID], ColumnElement[bool]]:
    def only(_user_id: UUID) -> ColumnElement[bool]:
        return model.org_id.is_(None)

    return only


def _placements_of_personal_tasks(user_id: UUID) -> ColumnElement[bool]:
    return TaskPlacementRecord.task_id.in_(select(TaskRecord.id).where(personal_tasks(user_id)))


NARROWED: Final[Mapping[type[ModelBase], Callable[[UUID], ColumnElement[bool]]]] = {
    TaskRecord: _personal_tasks_only,
    TaskSubtaskRecord: _of_personal_tasks(TaskSubtaskRecord),
    TaskCommentRecord: _of_personal_tasks(TaskCommentRecord),
    TaskAttachmentRecord: _of_personal_tasks(TaskAttachmentRecord),
    TaskAttachmentReleaseRecord: _of_personal_tasks(TaskAttachmentReleaseRecord),
    MeetingTaskSetRecord: _personal_sets,
    StickerRecord: _of_personal_tasks(StickerRecord),
    StickerStateRecord: _of_personal_tasks(StickerStateRecord),
    TaskStickerValueRecord: _of_personal_tasks(TaskStickerValueRecord),
    TaskClockSpanRecord: _of_personal_tasks(TaskClockSpanRecord),
}


# Таблицы с отложенным уникальным порядком: копия пропускает уже перенесённые по первичному ключу.
ARBITERS: Final[Mapping[type[ModelBase], tuple[str, ...]]] = {
    StickerStateRecord: ("id",),
    BoardStickerRecord: ("id",),
    TaskSubtaskRecord: ("id",),
    BoardColumnRecord: ("id",),
    TaskPlacementRecord: ("user_id", "task_id"),
}


def _rows(model: type[ModelBase]) -> PersonRows:
    rows = whole_rows(cast("Table", model.__table__), KEYS.get(model, "id"))
    rows = replace(rows, arbiter=ARBITERS.get(model, ()))
    only = NARROWED.get(model)
    return rows if only is None else replace(rows, only=only)


# Очередь возврата объектов не выгружается и не переезжает: её строки истекают сами.
EXPORTED: Final = tuple(
    _rows(model) for model in MODELS if model is not TaskAttachmentReleaseRecord
)
# Переезжают только личные задачи, поэтому и места — только у них.
COPIED: Final = tuple(
    replace(rows, only=_placements_of_personal_tasks)
    if rows.table.name == TaskPlacementRecord.__tablename__
    else rows
    for rows in EXPORTED
)


class TasksAccountData:
    """The `core.account_data_handlers` binding of tasks."""

    def __init__(self, transactions: HomeTransactions, ports: PortDirectory) -> None:
        self._transactions = transactions
        self._releases = AttachmentReleases(transactions, ports)

    @property
    def owner(self) -> str:
        """The slice's declaration."""
        return OWNER

    async def export(self, account: AccountRef) -> AsyncIterator[ExportFile]:
        """One JSON Lines file per table."""
        scope = TenancyScope(account.home, account.user_id)
        for rows in EXPORTED:
            lines = person_lines(self._transactions, scope, rows, account.user_id)
            yield ExportFile(f"{rows.table.name}.jsonl", lines)

    async def erase(self, account: AccountRef) -> None:
        """Delete the person's boards, personal tasks and sets in their home."""
        await self.purge(account)

    async def copy(self, account: AccountRef, to_home: Home) -> None:
        """Copy the rows that move with the person to the other home, in reference order."""
        for rows in COPIED:
            await copy_person_rows(
                self._transactions, rows, account.user_id, (account.home, to_home)
            )

    async def manifest(self, account: AccountRef) -> Mapping[str, str]:
        """A digest of each table's moving rows in the person's home."""
        scope = TenancyScope(account.home, account.user_id)
        return {
            rows.table.name: await person_digest(self._transactions, scope, rows, account.user_id)
            for rows in COPIED
        }

    async def purge(self, account: AccountRef) -> None:
        """Delete the person's rows in `account.home`; a workspace's tasks stay."""
        user_id = account.user_id
        async with self._transactions.begin(TenancyScope(account.home, user_id)) as session:
            await session.execute(
                delete(TaskSettingsRecord).where(TaskSettingsRecord.user_id == user_id)
            )
            await session.execute(delete(BoardRecord).where(BoardRecord.user_id == user_id))
            await session.execute(
                delete(TaskPlacementRecord).where(TaskPlacementRecord.user_id == user_id)
            )
            await session.execute(delete(TaskRecord).where(personal_tasks(user_id)))
            # Значения своих полей на задачах пространств остаются им строками описания (§3.15).
            await session.execute(KEEP_VALUES_SQL, {"person": user_id})
            await session.execute(
                delete(StickerRecord).where(
                    StickerRecord.user_id == user_id, StickerRecord.org_id.is_(None)
                )
            )
            await session.execute(
                delete(MeetingTaskSetRecord).where(
                    MeetingTaskSetRecord.user_id == user_id, MeetingTaskSetRecord.org_id.is_(None)
                )
            )
        while await self._releases.owner(TenancyScope(account.home, user_id)):
            pass

    async def remains(self, account: AccountRef) -> tuple[str, ...]:
        """The tables still holding the person's rows; a workspace's tasks are not remains."""
        scope = TenancyScope(account.home, account.user_id)
        tables = [cast("Table", model.__table__) for model in PERSONAL_MODELS]
        found = list(await tables_holding(self._transactions, scope, tables, account.user_id))
        user_id = account.user_id
        async with self._transactions.begin(scope, read_only=True) as session:
            held = (
                await session.execute(
                    select(
                        *(
                            exists().where(model.user_id == user_id, model.org_id.is_(None))
                            for model in SPACED_MODELS
                        )
                    )
                )
            ).one()
        found += [
            model.__tablename__ for model, left in zip(SPACED_MODELS, held, strict=True) if left
        ]
        return tuple(found)
