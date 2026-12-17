"""Queues title tasks for recent threads still named by their question (Leo §7.3).

A title task runs after the first answer; a model failure leaves the question as the title.
The periodic sweep finds recent threads in that state and sends the title task again, a
bounded batch at a time, so old conversations in «Recent chats» also receive model names.
The task itself waits until the thread has both its first question and answer.
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Final

import structlog
from sqlalchemy import select

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.agent.application.after_turn import (
    QUESTION_TITLE,
    TITLE_THREAD,
    ThreadQueue,
    ThreadTask,
)
from gorbusha.features.agent.infrastructure.thread_records import AgentThreadRecord

THREAD = AgentThreadRecord
WINDOW: Final = timedelta(days=7)
BATCH: Final = 20
log = structlog.stdlib.get_logger(__name__)


class TitleBackfill:
    """Requeues a bounded batch of recent question-titled threads that already have answers."""

    def __init__(
        self,
        transactions: Transactions,
        queue: ThreadQueue,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._transactions = transactions
        self._queue = queue
        self._clock = clock

    async def sweep(self) -> int:
        """Send title tasks for due threads; how many were queued."""
        since = self._clock() - WINDOW
        statement = (
            select(THREAD.id, THREAD.user_id)
            .where(THREAD.title_source == QUESTION_TITLE, THREAD.last_activity_at >= since)
            .order_by(THREAD.last_activity_at.desc(), THREAD.id)
            .limit(BATCH)
        )
        async with self._transactions.begin(TenancyScope(), read_only=True, sweep=True) as session:
            rows = (await session.execute(statement)).all()
        for thread_id, user_id in rows:
            await self._queue.send(TITLE_THREAD, ThreadTask(user_id=user_id, thread_id=thread_id))
        if rows:
            log.info("Заголовки тредов Leo досылаются", threads=len(rows))
        return len(rows)
