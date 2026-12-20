"""The minute's sweep of clarifying questions: expiry and lost hand-overs (ADR 0102)."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Final
from uuid import UUID

import structlog
from sqlalchemy import select, update

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.kv.connection import REDIS_FAILURES
from gorbusha.core.tasks.errors import TaskQueueUnavailableError
from gorbusha.features.agent.application.clarifications import (
    RESUME_CLARIFICATION,
    ClarificationPayload,
    ClarificationQueue,
)
from gorbusha.features.agent.application.run_close import RunCloser
from gorbusha.features.agent.domain.clarifications import ClarificationStatus
from gorbusha.features.agent.domain.runs import CloseReason, RunStatus
from gorbusha.features.agent.infrastructure.clarification_records import AgentClarificationRecord
from gorbusha.features.agent.infrastructure.run_records import AgentRunRecord
from gorbusha.features.agent.infrastructure.thread_records import AgentThreadRecord

CLARIFICATION = AgentClarificationRecord
RUN = AgentRunRecord
BATCH: Final = 200
# Повтор ответа не чаще раза в минуту: задача решает claim одним условием.
HAND_OVER_AGAIN: Final = timedelta(minutes=1)
log = structlog.stdlib.get_logger(__name__)


class ClarificationSweeps:
    """Settles expired questions and re-sends answers whose continuation was lost."""

    def __init__(
        self,
        transactions: Transactions,
        parts: tuple[ClarificationQueue, RunCloser],
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._transactions = transactions
        self._queue, self._closer = parts
        self._clock = clock

    async def sweep(self) -> int:
        """Expire stale questions, re-send answered ones; how many rows moved."""
        now = self._clock()
        expired = await self._expire_due(now)
        resent = await self._resend_answered(now)
        if expired or resent:
            log.info("Обход уточняющих вопросов Leo", expired=expired, resent=resent)
        return expired + resent

    async def _expire_due(self, now: datetime) -> int:
        """Mark questions past their hour expired and close their paused runs."""
        async with self._transactions.begin(TenancyScope(), read_only=True, sweep=True) as session:
            rows = (
                await session.execute(
                    select(CLARIFICATION.id, CLARIFICATION.user_id)
                    .where(
                        CLARIFICATION.status == ClarificationStatus.PROPOSED.value,
                        CLARIFICATION.expires_at <= now,
                    )
                    .order_by(CLARIFICATION.expires_at)
                    .limit(BATCH)
                )
            ).all()
        moved = 0
        for clarification_id, user_id in rows:
            if await self._expire_one(clarification_id, user_id, now):
                moved += 1
        return moved

    async def _expire_one(self, clarification_id: UUID, user_id: UUID, now: datetime) -> bool:
        """Expire one question in its person's transaction; close its paused run."""
        closed = False
        expired: tuple[UUID, UUID] | None = None
        async with self._transactions.begin(TenancyScope(user_id)) as session:
            row = (
                await session.execute(
                    update(CLARIFICATION)
                    .where(
                        CLARIFICATION.id == clarification_id,
                        CLARIFICATION.user_id == user_id,
                        CLARIFICATION.status == ClarificationStatus.PROPOSED.value,
                        CLARIFICATION.expires_at <= now,
                    )
                    .values(
                        status=ClarificationStatus.EXPIRED.value,
                        updated_at=now,
                    )
                    .returning(CLARIFICATION.run_id, CLARIFICATION.thread_id)
                )
            ).one_or_none()
            if row is not None:
                run_id, thread_id = row
                expired = (run_id, thread_id)
                thread = await session.scalar(
                    select(AgentThreadRecord).where(AgentThreadRecord.id == thread_id)
                )
                if thread is not None:
                    closed = await self._closer.close(
                        session, (run_id, thread), CloseReason.CLARIFICATION_EXPIRED
                    )
        if expired is None:
            return False
        if closed:
            await self._closer.ended(expired[0], CloseReason.CLARIFICATION_EXPIRED)
        return True

    async def _resend_answered(self, now: datetime) -> int:
        """Hand answered questions whose paused run is still waiting back to the agent queue."""
        async with self._transactions.begin(TenancyScope(), read_only=True, sweep=True) as session:
            rows = (
                await session.execute(
                    select(
                        CLARIFICATION.id,
                        CLARIFICATION.user_id,
                        CLARIFICATION.run_id,
                        CLARIFICATION.thread_id,
                    )
                    .join(RUN, RUN.id == CLARIFICATION.run_id)
                    .where(
                        CLARIFICATION.status == ClarificationStatus.ANSWERED.value,
                        RUN.status == RunStatus.PAUSED.value,
                        CLARIFICATION.answered_at <= now - HAND_OVER_AGAIN,
                    )
                    .order_by(CLARIFICATION.answered_at)
                    .limit(BATCH)
                )
            ).all()
        sent = 0
        for clarification_id, user_id, run_id, thread_id in rows:
            payload = ClarificationPayload(
                user_id=user_id,
                run_id=run_id,
                thread_id=thread_id,
                clarification_id=clarification_id,
            )
            try:
                await self._queue.send(RESUME_CLARIFICATION, payload)
            except (*REDIS_FAILURES, TaskQueueUnavailableError) as error:
                log.warning(
                    "Ответ на уточняющий вопрос Leo снова не передан",
                    error_type=type(error).__name__,
                )
                continue
            sent += 1
        return sent
