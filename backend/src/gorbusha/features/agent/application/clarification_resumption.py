"""Taking a paused run back after the person answered its clarifying question."""

from dataclasses import dataclass
from uuid import UUID

import structlog
from pydantic import ValidationError
from sqlalchemy import select, update

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kv.connection import REDIS_FAILURES
from gorbusha.features.agent.application.clarifications import ClarificationPayload
from gorbusha.features.agent.application.run_progress import RunProgressStore
from gorbusha.features.agent.application.run_resumption import ResumeOutcome
from gorbusha.features.agent.application.turn_task import TurnPayload
from gorbusha.features.agent.domain.clarifications import ClarificationStatus
from gorbusha.features.agent.domain.runs import RunStatus
from gorbusha.features.agent.infrastructure.clarification_records import AgentClarificationRecord
from gorbusha.features.agent.infrastructure.run_log import RunLog
from gorbusha.features.agent.infrastructure.run_metrics import RunMetrics
from gorbusha.features.agent.infrastructure.run_records import AgentRunRecord
from gorbusha.features.agent.infrastructure.thread_lease import ThreadLeases
from gorbusha.features.agent.infrastructure.turn_graph import TurnGraph, paused_terms
from gorbusha.features.agent.infrastructure.turn_saver import TurnSaver

RUN = AgentRunRecord
CLARIFICATION = AgentClarificationRecord
log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class ResumedClarification:
    """A run taken back after its question was answered."""

    payload: TurnPayload
    clarification_id: UUID
    after: int


class ClarificationResumption:
    """Takes paused runs back once their clarifying question was answered."""

    def __init__(
        self,
        transactions: Transactions,
        frame: tuple[TurnGraph, TurnSaver, RunLog, ThreadLeases],
        metrics: RunMetrics,
    ) -> None:
        self._transactions = transactions
        self._graph, self._frames, self._log, self._leases = frame
        self._metrics = metrics

    async def claim(self, resume: ClarificationPayload) -> ResumedClarification | ResumeOutcome:
        """The run, taken back for its next round; or why it cannot be."""
        found = await self._kept(resume)
        if found is None:
            return self._counted(ResumeOutcome.CHECKPOINT_LOST)
        payload, after = found
        if not await self._leases.take(payload.thread_id, payload.run_id):
            return self._counted(ResumeOutcome.CLOSED)
        async with self._transactions.begin(payload.scope()) as session:
            won = await session.scalar(
                update(RUN)
                .where(
                    RUN.id == payload.run_id,
                    RUN.user_id == payload.user_id,
                    RUN.status == RunStatus.PAUSED.value,
                )
                .values(status=RunStatus.RUNNING.value)
                .returning(RUN.id)
            )
            if won is not None:
                progress = RunProgressStore(self._transactions)
                await progress.delete_in_session(session, payload.run_id)
                await progress.create_in_session(
                    session,
                    payload,
                    segment=1,
                    resumed_clarification_id=resume.clarification_id,
                )
        if won is None:
            await self._leases.release(payload.thread_id, payload.run_id)
            await self._frames.forget(payload.run_id)
            return self._counted(ResumeOutcome.CLOSED)
        self._metrics.resumed_run(ResumeOutcome.RESUMED.value)
        return ResumedClarification(payload, resume.clarification_id, after)

    async def _kept(self, resume: ClarificationPayload) -> tuple[TurnPayload, int] | None:
        """The paused turn's terms and its log's last event, while both are kept."""
        try:
            terms = await paused_terms(self._graph, resume.run_id)
            last = await self._log.last(resume.run_id)
        except REDIS_FAILURES as error:
            log.warning("Кадр хода Leo не прочитан", error_type=type(error).__name__)
            return None
        if terms is None or last is None:
            return None
        try:
            payload = TurnPayload.model_validate(terms)
        except ValidationError:
            log.exception("Условия хода Leo в кадре не читаются", run=resume.run_id)
            return None
        same = (payload.run_id, payload.user_id)
        if same != (resume.run_id, resume.user_id):
            log.error("Кадр хода Leo не совпал с передачей", run=resume.run_id)
            return None
        async with self._transactions.begin(payload.scope(), read_only=True) as session:
            record = await session.scalar(
                select(CLARIFICATION.id).where(
                    CLARIFICATION.id == resume.clarification_id,
                    CLARIFICATION.user_id == resume.user_id,
                    CLARIFICATION.run_id == resume.run_id,
                    CLARIFICATION.thread_id == resume.thread_id,
                    CLARIFICATION.status == ClarificationStatus.ANSWERED.value,
                )
            )
        if record is None:
            return None
        return payload, last.seq

    def _counted(self, outcome: ResumeOutcome) -> ResumeOutcome:
        self._metrics.resumed_run(outcome.value)
        return outcome
