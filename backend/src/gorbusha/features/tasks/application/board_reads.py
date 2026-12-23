"""A person's boards and one board with its cards (tasks plan §3.3, §3.5 flow 2, §3.14).

A board shows its open cards and those done within 30 days (TK-D5) that its person may
still read; the count of a board is the same set. A read first sets the board right
(`landing`), under the board's lock, so the cards come in their settled order. The cards'
names, spaces, counts, covers, values and time fields are read once for the whole board, and
the covers' preview links are signed after the read's transaction closes.
"""

from collections import defaultdict
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any, Final
from uuid import UUID

from sqlalchemy import ColumnElement, and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import Principal
from gorbusha.features.tasks.application.attachment_views import with_cover_previews
from gorbusha.features.tasks.application.board_access import (
    board_and_incoming,
    incoming_board,
    owned_board,
    shown,
    visible_boards,
)
from gorbusha.features.tasks.application.board_views import (
    BoardDetailView,
    BoardSummaryView,
    BoardsView,
    PlacedCard,
    column_of,
)
from gorbusha.features.tasks.application.landing import Landing, reconcile, waiting_for
from gorbusha.features.tasks.application.part_reads import counted_of
from gorbusha.features.tasks.application.placements import lock_board
from gorbusha.features.tasks.application.sticker_views import card_values_json, values_of
from gorbusha.features.tasks.application.task_parts import CardRecord
from gorbusha.features.tasks.application.views import CardView, Wanted, card_of, context_of
from gorbusha.features.tasks.domain.boards import BoardIcon
from gorbusha.features.tasks.domain.placement import BoardColumn
from gorbusha.features.tasks.domain.tasks import TaskStatus
from gorbusha.features.tasks.infrastructure.attachment_records import TaskAttachmentRecord
from gorbusha.features.tasks.infrastructure.board_records import (
    BoardColumnRecord,
    BoardRecord,
    TaskPlacementRecord,
)
from gorbusha.features.tasks.infrastructure.task_records import TASK_RESOURCE, TaskRecord
from gorbusha.features.tasks.infrastructure.thread_records import (
    TaskCommentRecord,
    TaskSubtaskRecord,
)
from gorbusha.features.workspaces.contracts import ACCESS_POLICY, Viewer

PLACED = TaskPlacementRecord
CARD_COLUMNS: Final = (
    TaskRecord.id, TaskRecord.user_id, TaskRecord.org_id, TaskRecord.title, TaskRecord.status,
    TaskRecord.priority, TaskRecord.starts_on, TaskRecord.due_on, TaskRecord.assignee_user_id,
    TaskRecord.assignee_name, TaskRecord.recurrence, TaskRecord.leo_fields, TaskRecord.source,
    TaskRecord.cover_attachment_id, TaskRecord.source_chat_messenger, TaskRecord.source_chat_title,
    TaskRecord.stopwatch_since, TaskRecord.stopwatch_total_ms,
    TaskRecord.stopwatch_by_column, TaskRecord.timer_length_ms, TaskRecord.timer_ends_at,
    TaskRecord.timer_paused_left_ms, TaskRecord.plan_minutes, TaskRecord.fact_minutes,
)  # fmt: skip


class BoardReads:
    """Reads the person's boards, setting each right first."""

    def __init__(
        self,
        transactions: Transactions,
        ports: PortDirectory,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._clock = clock

    def readable(self, viewer: UUID, account_id: UUID | None = None) -> ColumnElement[bool]:
        """The tasks the person may read now: personal, or the account's."""
        return self._ports.get(ACCESS_POLICY).readable(
            TASK_RESOURCE, Viewer(viewer, account_id=account_id)
        )

    async def boards(self, principal: Principal) -> BoardsView:
        """The person's boards, the incoming board landed first."""
        viewer, now = principal.user_id, self._clock()
        account = principal.account_id
        async with self._transactions.begin(principal.scope()) as session:
            incoming = await incoming_board(session, viewer, account)
            if incoming is not None:
                await lock_board(session, incoming)
                await reconcile(
                    session,
                    viewer,
                    Landing(
                        incoming,
                        incoming=True,
                        readable=self.readable(viewer, account),
                        now=now,
                        account_id=account,
                    ),
                )
            return await self.listing(session, viewer, now, account)

    async def listing(
        self,
        session: AsyncSession,
        viewer: UUID,
        now: datetime,
        account_id: UUID | None = None,
    ) -> BoardsView:
        """The boards with their counts and the waiting incoming work, as they are."""
        boards = list(
            await session.scalars(
                select(BoardRecord)
                .where(visible_boards(viewer, account_id))
                .order_by(BoardRecord.created_at, BoardRecord.id)
            )
        )
        incoming = await incoming_board(session, viewer, account_id)
        counts = await self._counts(session, viewer, now, account_id)
        waiting = await session.scalar(
            select(func.count())
            .select_from(TaskRecord)
            .where(self.readable(viewer, account_id), waiting_for(viewer))
        )
        items = tuple(summary_of(board, incoming, counts.get(board.id, 0)) for board in boards)
        return BoardsView(items, incoming, waiting or 0)

    async def owned(self, principal: Principal, board_id: UUID) -> None:
        """Whether the board is the person's; 404 otherwise."""
        async with self._transactions.begin(principal.scope(), read_only=True) as session:
            await owned_board(session, principal.user_id, board_id, account_id=principal.account_id)

    async def detail(self, principal: Principal, board_id: UUID) -> BoardDetailView:
        """The board with its cards, set right first.

        Four statements when nothing moves — the transaction's settings, the board with the person's
        incoming board and whether work waits for it, under its lock, the columns, the cards with
        their counts and covers (§3.11); the incoming board reads what lands only when something
        waits.
        """
        viewer, now = principal.user_id, self._clock()
        account = principal.account_id
        readable = self.readable(viewer, account)
        async with self._transactions.begin(principal.scope()) as session:
            waits = and_(readable, waiting_for(viewer))
            board, incoming, landing, stickers = await board_and_incoming(
                session, viewer, board_id, waits, account
            )
            columns = list(
                await session.scalars(
                    select(BoardColumnRecord)
                    .where(BoardColumnRecord.board_id == board_id)
                    .order_by(BoardColumnRecord.position)
                )
            )
            rows = await self._cards(session, board_id, now, readable)
            known = (
                [BoardColumn(c.id, TaskStatus(c.kind), c.position) for c in columns],
                [(row.task.id, row.column_id, TaskStatus(row.task.status)) for row in rows],
            )
            rule = readable if account is None else self.readable(viewer)
            if await reconcile(session, viewer, Landing(board_id, landing, rule, now), known):
                await session.refresh(board)
                rows = await self._cards(session, board_id, now, readable)
            view = await self._view(session, viewer, (board, incoming, columns), (rows, now))
            view = replace(view, stickers=tuple(stickers))
        signed = iter(
            await with_cover_previews(
                self._ports, principal.scope(), [card for c in view.columns for card in c.cards]
            )
        )
        laid = tuple(
            replace(column, cards=tuple(next(signed) for _ in column.cards))
            for column in view.columns
        )
        return replace(view, columns=laid)

    async def _cards(
        self, session: AsyncSession, board_id: UUID, now: datetime, readable: ColumnElement[bool]
    ) -> list[PlacedCard]:
        """The board's shown cards in order, each with its column, counts and cover."""
        # Только поля карточки, строками, без учёта объектов ORM: у тысячи задач это заметно.
        visible_tasks = (
            select(TaskRecord.id.label("task_id"), PLACED.column_id, PLACED.rank)
            .join(PLACED, PLACED.task_id == TaskRecord.id)
            .where(PLACED.board_id == board_id, readable, shown(now))
            .cte("visible_tasks")
            .prefix_with("MATERIALIZED")
        )
        subtasks = (
            select(
                TaskSubtaskRecord.task_id.label("task_id"),
                func.count().filter(TaskSubtaskRecord.done).label("done"),
                func.count().label("total"),
            )
            .join(visible_tasks, visible_tasks.c.task_id == TaskSubtaskRecord.task_id)
            .group_by(TaskSubtaskRecord.task_id)
            .subquery()
        )
        comments = (
            select(TaskCommentRecord.task_id.label("task_id"), func.count().label("count"))
            .join(visible_tasks, visible_tasks.c.task_id == TaskCommentRecord.task_id)
            .group_by(TaskCommentRecord.task_id)
            .subquery()
        )
        files = (
            select(TaskAttachmentRecord.task_id.label("task_id"), func.count().label("count"))
            .join(visible_tasks, visible_tasks.c.task_id == TaskAttachmentRecord.task_id)
            .group_by(TaskAttachmentRecord.task_id)
            .subquery()
        )
        cover = TaskAttachmentRecord.__table__.alias("cover")
        rows = await session.execute(
            select(
                *CARD_COLUMNS,
                visible_tasks.c.column_id,
                func.coalesce(subtasks.c.done, 0),
                func.coalesce(subtasks.c.total, 0),
                func.coalesce(comments.c.count, 0),
                func.coalesce(files.c.count, 0),
                cover.c.held_object_id,
                card_values_json(board_id),
            )
            .join(visible_tasks, visible_tasks.c.task_id == TaskRecord.id)
            .outerjoin(subtasks, subtasks.c.task_id == TaskRecord.id)
            .outerjoin(comments, comments.c.task_id == TaskRecord.id)
            .outerjoin(files, files.c.task_id == TaskRecord.id)
            .outerjoin(cover, cover.c.id == TaskRecord.cover_attachment_id)
            .order_by(visible_tasks.c.rank)
        )  # fmt: skip
        placed: list[PlacedCard] = []
        width = len(CARD_COLUMNS)
        for row in rows:
            fields: tuple[Any, ...] = tuple(row)
            card = CardRecord(*fields[:width])
            column_id, done, total, comments, files, held, values = fields[width:]
            counted = counted_of((done, total, comments, files, held))
            placed.append(PlacedCard(card, column_id, counted, values_of(values)))
        return placed

    async def _view(
        self,
        session: AsyncSession,
        viewer: UUID,
        board: tuple[BoardRecord, bool, list[BoardColumnRecord]],
        cards: tuple[list[PlacedCard], datetime],
    ) -> BoardDetailView:
        record, incoming, columns = board
        rows, now = cards
        counted = {row.task.id: row.counted for row in rows}
        tasks = [row.task for row in rows]
        context = await context_of(session, self._ports, viewer, tasks, Wanted(counted=counted))
        placed: defaultdict[UUID, list[CardView]] = defaultdict(list)
        for row in rows:
            placed[row.column_id].append(card_of(row.task, viewer, context, row.values))
        heads = tuple(column_of(column, placed[column.id]) for column in columns)
        summary = summary_of(record, record.id if incoming else None, len(rows))
        return BoardDetailView(summary, heads, record.revision, now)

    async def _counts(
        self,
        session: AsyncSession,
        viewer: UUID,
        now: datetime,
        account_id: UUID | None = None,
    ) -> dict[UUID, int]:
        rows = await session.execute(
            select(PLACED.board_id, func.count())
            .join(TaskRecord, TaskRecord.id == PLACED.task_id)
            .where(self.readable(viewer, account_id), shown(now))
            .group_by(PLACED.board_id)
        )
        return {board_id: count for board_id, count in rows}


def summary_of(board: BoardRecord, incoming: UUID | None, task_count: int) -> BoardSummaryView:
    """A board's summary."""
    return BoardSummaryView(
        board.id, board.name, BoardIcon(board.icon), board.id == incoming, task_count,
        board.created_at, board.org_id,
    )  # fmt: skip
