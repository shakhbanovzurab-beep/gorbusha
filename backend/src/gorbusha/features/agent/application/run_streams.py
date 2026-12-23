"""A run's stream as the API serves it: open, resumed, or stopped (ADR 0032; agent plan §3.5).

Only the run's person reads or stops it (404 `run_not_found` for anyone else). A stream
follows the run's log from the number the client saw; a log gone (an hour after its last
write, ten minutes after the run's end) is 410
`run_events_gone`, and the client reloads the thread. When a run's log stays silent for 45 s,
its record is read: a run that ended there — its worker committed the end but could not write
it to the log — ends the stream with the answer and the end its record holds, so no client waits
for an end that already happened or keeps half an answer. "Stop" is a request the run's worker
reads within half a second; asking again, or after the end, changes nothing.
"""

from collections.abc import AsyncGenerator
from dataclasses import dataclass
from datetime import datetime, timedelta
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kv.connection import REDIS_FAILURES
from gorbusha.features.agent.domain.clarifications import ClarificationStatus
from gorbusha.features.agent.domain.endings import Ending, paused, recorded
from gorbusha.features.agent.domain.runs import STREAM_STALL, RunStatus
from gorbusha.features.agent.domain.stream import EventKind, StreamEvent
from gorbusha.features.agent.domain.threads import MessageRole
from gorbusha.features.agent.infrastructure.clarification_records import AgentClarificationRecord
from gorbusha.features.agent.infrastructure.log_tail import LogTail, Silence
from gorbusha.features.agent.infrastructure.run_log import RunLog
from gorbusha.features.agent.infrastructure.run_metrics import RunMetrics
from gorbusha.features.agent.infrastructure.run_records import AgentActionRecord, AgentRunRecord
from gorbusha.features.agent.infrastructure.thread_lease import ThreadLeases
from gorbusha.features.agent.infrastructure.thread_records import SPOKEN, AgentMessageRecord
from gorbusha.features.identity.contracts import Principal

RUN = AgentRunRecord


@dataclass(frozen=True, slots=True)
class RunRecord:
    """What the API reads of a run."""

    run_id: UUID
    started_at: datetime
    thread_id: UUID
    status: RunStatus
    code: str | None


def unavailable() -> AppError:
    """Valkey did not answer."""
    return AppError("agent_unavailable", HTTPStatus.SERVICE_UNAVAILABLE)


class RunStreams:
    """Serves and stops the person's runs."""

    def __init__(
        self,
        transactions: Transactions,
        logs: tuple[RunLog, LogTail],
        leases: ThreadLeases,
        metrics: RunMetrics,
        silence: timedelta = STREAM_STALL,
    ) -> None:
        self._transactions = transactions
        self._log, self._tail = logs
        self._leases = leases
        self._metrics = metrics
        self._silence = silence

    async def owned(self, principal: Principal, run_id: UUID) -> RunRecord:
        """The person's run; `run_not_found` for any other."""
        async with self._transactions.begin(principal.scope(), read_only=True) as session:
            row = (
                await session.execute(
                    select(RUN.id, RUN.started_at, RUN.thread_id, RUN.status, RUN.outcome_code)
                    .where(RUN.id == run_id, RUN.user_id == principal.user_id)
                    .limit(1)
                )
            ).one_or_none()
        if row is None:
            raise AppError("run_not_found", HTTPStatus.NOT_FOUND)
        return RunRecord(row[0], row[1], row[2], RunStatus(row[3]), row[4])

    async def resumable(self, principal: Principal, run_id: UUID) -> RunRecord:
        """The person's run whose log is still kept; 410 `run_events_gone` once it is gone."""
        run = await self.owned(principal, run_id)
        try:
            kept = await self._log.kept(run_id)
        except REDIS_FAILURES as error:
            raise unavailable() from error
        if not kept:
            self._metrics.resumed("gone")
            raise AppError("run_events_gone", HTTPStatus.GONE)
        self._metrics.resumed("served")
        return run

    def events(self, principal: Principal, run_id: UUID, after: int) -> AsyncGenerator[StreamEvent]:
        """The run's events after number `after`, to its one terminal event."""
        silence = Silence(self._silence, lambda seq: self._ended(principal, run_id, seq))
        return self._tail.follow(run_id, after, silence)

    async def stop(self, principal: Principal, run_id: UUID) -> None:
        """Ask the person's run to stop."""
        await self.owned(principal, run_id)
        try:
            await self._leases.ask_to_stop(run_id)
        except REDIS_FAILURES as error:
            raise unavailable() from error

    async def _ended(self, principal: Principal, run_id: UUID, seq: int) -> tuple[StreamEvent, ...]:
        """The run's last events by its record: the whole answer, which the silent log may have
        lost a part of, and the end; nothing while the run goes on."""
        run = await self.owned(principal, run_id)
        if run.status is RunStatus.PAUSED:
            pause = await self._pause(principal, run)
            return () if pause is None else (StreamEvent(seq + 1, *pause.terminal(None)),)
        ending = recorded(run.status, run.code)
        if ending is None:
            return ()
        answer = await self._answer(principal, run)
        if answer is None:
            return (StreamEvent(seq + 1, *ending.terminal(None)),)
        answer_id, text = answer
        return (
            StreamEvent(seq + 1, EventKind.TEXT_REPLACE, {"text": text}),
            StreamEvent(seq + 2, *ending.terminal(answer_id)),
        )

    async def _pause(self, principal: Principal, run: RunRecord) -> Ending | None:
        """What a paused run waits for: its action, else its question."""
        action_id = await self._awaited(principal, run)
        if action_id is not None:
            return paused(action_id)
        clarification_id = await self._awaiting_clarification(principal, run)
        return None if clarification_id is None else paused(clarification_id=clarification_id)

    async def _awaited(self, principal: Principal, run: RunRecord) -> UUID | None:
        """The action a paused run waits for."""
        async with self._transactions.begin(principal.scope(), read_only=True) as session:
            return await session.scalar(
                select(AgentActionRecord.id)
                .where(AgentActionRecord.run_id == run.run_id)
                .order_by(AgentActionRecord.created_at.desc())
                .limit(1)
            )

    async def _awaiting_clarification(self, principal: Principal, run: RunRecord) -> UUID | None:
        """The question a paused run waits on."""
        async with self._transactions.begin(principal.scope(), read_only=True) as session:
            return await session.scalar(
                select(AgentClarificationRecord.id)
                .where(
                    AgentClarificationRecord.run_id == run.run_id,
                    AgentClarificationRecord.status == ClarificationStatus.PROPOSED.value,
                )
                .order_by(AgentClarificationRecord.created_at.desc())
                .limit(1)
            )

    async def _answer(self, principal: Principal, run: RunRecord) -> tuple[UUID, str] | None:
        """The answer the run kept: its id and its text."""
        message = AgentMessageRecord
        async with self._transactions.begin(principal.scope(), read_only=True) as session:
            row = (
                await session.execute(
                    select(message.id, message.text).where(
                        message.thread_id == run.thread_id,
                        message.run_id == run.run_id,
                        message.role == MessageRole.ASSISTANT.value,
                        SPOKEN,
                        message.created_at >= run.started_at,
                    )
                )
            ).first()
        return None if row is None else (row.id, row.text)
