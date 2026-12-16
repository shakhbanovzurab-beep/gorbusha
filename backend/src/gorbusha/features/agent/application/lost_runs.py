"""Runs whose worker was lost: continued from their checkpoint, or ended when none exists.

A minute's tick lists, as the sweep role, the runs still `running` that started more than
30 s ago; a run whose thread lease is no longer its own has no worker behind it. A run with
a durable progress row is handed to the `agent` queue for its next segment — the conditional
claim there makes repeated sweeps harmless — and keeps its run, stream and thread. A run
without progress (an older run or one lost before admission finished) ends `failed` with
`process_lost` in its person's transaction, with the same condition the worker's end uses;
the winner writes `run.failed` after the log's last event and gives back the run's count.
"""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Final, cast
from uuid import UUID

import structlog
from sqlalchemy import delete, select, update

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.kv.connection import REDIS_FAILURES
from gorbusha.core.tasks.errors import TaskQueueUnavailableError
from gorbusha.features.agent.application.run_continuation import (
    CONTINUE_RUN,
    ContinuePayload,
    ContinueQueue,
)
from gorbusha.features.agent.domain.endings import failed
from gorbusha.features.agent.domain.runs import LEASE_TTL, Channel, RunFailure, RunStatus
from gorbusha.features.agent.domain.stream import StreamEvent
from gorbusha.features.agent.infrastructure.fleet import Fleet
from gorbusha.features.agent.infrastructure.progress_records import AgentRunProgressRecord
from gorbusha.features.agent.infrastructure.run_log import RunLog
from gorbusha.features.agent.infrastructure.run_metrics import RunMetrics
from gorbusha.features.agent.infrastructure.run_records import AgentRunRecord
from gorbusha.features.agent.infrastructure.thread_lease import ThreadLeases

RUN = AgentRunRecord
PROGRESS = AgentRunProgressRecord
BATCH: Final = 200
log = structlog.stdlib.get_logger(__name__)


class LostRuns:
    """The minute's sweep of runs without a worker."""

    def __init__(
        self,
        transactions: Transactions,
        valkey_parts: tuple[RunLog, ThreadLeases, Fleet],
        metrics: RunMetrics,
        tasks: ContinueQueue,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._transactions = transactions
        self._log, self._leases, self._fleet = valkey_parts
        self._metrics = metrics
        self._tasks = tasks
        self._clock = clock

    async def sweep(self) -> int:
        """Continue or end the database's lost runs; how many were ended."""
        now = self._clock()
        due = (
            select(RUN.id, RUN.started_at, RUN.thread_id, RUN.user_id, PROGRESS.segment)
            .outerjoin(PROGRESS, PROGRESS.run_id == RUN.id)
            .where(RUN.status == RunStatus.RUNNING.value, RUN.started_at < now - LEASE_TTL)
            .order_by(RUN.started_at)
            .limit(BATCH)
        )
        async with self._transactions.begin(TenancyScope(), read_only=True, sweep=True) as session:
            rows = (await session.execute(due)).all()
        ended, continued = 0, 0
        for run_id, started_at, thread_id, user_id, raw_segment in rows:
            if await self._leases.holder(thread_id) == run_id:
                continue
            segment = cast("int | None", raw_segment)
            if segment is not None:
                if await self._continue(run_id, thread_id, user_id, segment):
                    continued += 1
                continue
            if await self._end(TenancyScope(user_id), (run_id, started_at), now):
                ended += 1
                self._metrics.ended(Channel.WEB, RunFailure.PROCESS_LOST.value)
                await self._close_log(run_id)
                await self._fleet.release(user_id, run_id)
        if ended or continued:
            log.info("Потерянные ходы Leo: обход", ended=ended, continued=continued)
        return ended

    async def _continue(self, run_id: UUID, thread_id: UUID, user_id: UUID, segment: int) -> bool:
        payload = ContinuePayload(
            user_id=user_id, run_id=run_id, thread_id=thread_id, expected_segment=segment
        )
        try:
            await self._tasks.send(CONTINUE_RUN, payload)
        except (*REDIS_FAILURES, TaskQueueUnavailableError) as error:
            log.warning(
                "Продолжение потерянного хода Leo не передано",
                error_type=type(error).__name__,
            )
            return False
        return True

    async def _end(self, scope: TenancyScope, run: tuple[UUID, datetime], now: datetime) -> bool:
        run_id, started_at = run
        async with self._transactions.begin(scope) as session:
            won = await session.scalar(
                update(RUN)
                .where(
                    RUN.id == run_id,
                    RUN.started_at == started_at,
                    RUN.status == RunStatus.RUNNING.value,
                )
                .values(
                    status=RunStatus.FAILED.value,
                    outcome_code=RunFailure.PROCESS_LOST.value,
                    ended_at=now,
                )
                .returning(RUN.id)
            )
            if won is not None:
                await session.execute(delete(PROGRESS).where(PROGRESS.run_id == run_id))
        return won is not None

    async def _close_log(self, run_id: UUID) -> None:
        kind, data = failed(RunFailure.PROCESS_LOST).terminal(None)
        try:
            last = await self._log.last(run_id)
            await self._log.append(
                run_id, (StreamEvent((last.seq if last else 0) + 1, kind, data),)
            )
        except REDIS_FAILURES as error:
            # Поток клиента возьмёт конец из записи хода после 45 с тишины.
            log.warning("Конец потерянного хода не попал в журнал", error_type=type(error).__name__)
