"""An agent worker drives one segment of a run; a long run hands over to the next segment.

The segment first makes sure it is still wanted and still holds its thread, then goes through
the frame — context, the model's rounds and the tools between them — within its soft and hard
time budgets. A completed round writes its rows and checkpoint together; a segment that used
its budget, or a worker lost mid-run, is continued by another task from that durable state in
the same run and stream. Whatever ends the run ends it once: the final transaction moves the
run from `running` with a condition, deletes its progress row and keeps the answer with the
text the model wrote and the steps it took, even when stopped or failed midway. A run that
paused on a card comes back here once its action ended (Leo §5.3): taken back from the frame,
it writes its epilogue in the same run with time of its own, or continues that epilogue in
fresh segments. A lost lease writes nothing more.
"""

import asyncio
import time
from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID

import structlog

from gorbusha.core.ai.errors import AiCallError
from gorbusha.core.kv.connection import REDIS_FAILURES
from gorbusha.features.agent.application.clarification_resumption import (
    ClarificationResumption,
)
from gorbusha.features.agent.application.clarifications import ClarificationPayload
from gorbusha.features.agent.application.injection_watch import injection_watch
from gorbusha.features.agent.application.model_stream import (
    AnswerBuffer,
    EmptyAnswerError,
    ModelStalledError,
)
from gorbusha.features.agent.application.run_checkpoint import Checkpoint, apply_state
from gorbusha.features.agent.application.run_close import RunCloser
from gorbusha.features.agent.application.run_context import RunOverError, ThreadGoneError
from gorbusha.features.agent.application.run_continuation import (
    Attempt,
    ContinuePayload,
    ContinueQueue,
)
from gorbusha.features.agent.application.run_engine_output import (
    Handoff,
    failure_of,
    finish_run,
    handoff,
    pause_ending,
    restored_pause,
    times_of,
)
from gorbusha.features.agent.application.run_engine_parts import EngineParts
from gorbusha.features.agent.application.run_registry import ActiveRun
from gorbusha.features.agent.application.run_resumption import (
    ResumeOutcome,
    ResumePayload,
    RunResumption,
)
from gorbusha.features.agent.application.run_steps import RunSteps
from gorbusha.features.agent.application.run_steps_types import RunState
from gorbusha.features.agent.application.run_work import RunWork
from gorbusha.features.agent.application.steps_checkpoint import (
    PauseRestoredError,
    RunOwnershipLostError,
    SegmentBoundaryError,
)
from gorbusha.features.agent.application.turn_route import turn_model_route
from gorbusha.features.agent.application.turn_task import RunEmitter, TurnPayload
from gorbusha.features.agent.domain.endings import (
    Ending,
    answered,
    cancelled,
    failed,
    stopped,
)
from gorbusha.features.agent.domain.pauses import PauseKind, PauseRef
from gorbusha.features.agent.domain.runs import SEGMENT_HARD, RunFailure
from gorbusha.features.agent.infrastructure.steady_log import SteadyLog
from gorbusha.features.agent.infrastructure.turn_graph import TurnAnswer, resume_turn, run_turn

log = structlog.stdlib.get_logger(__name__)


class RunEngine:
    """Drives the segments sent to this worker."""

    def __init__(
        self,
        parts: EngineParts,
        tasks: ContinueQueue | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._parts = parts
        self._tasks = tasks
        self._clock = clock
        self._monotonic = monotonic
        frame = (parts.graph, parts.frames, parts.run_log, parts.leases)
        self._resumption = RunResumption(parts.transactions, frame, parts.telemetry.metrics)
        self._clarification_resumption = ClarificationResumption(
            parts.transactions, frame, parts.telemetry.metrics
        )
        self._closer = RunCloser((parts.transactions, parts.outbox), (parts.run_log, parts.frames))

    async def run(self, payload: TurnPayload) -> None:
        """Claim the admitted run's first segment and drive it."""
        user_id = payload.scope().user_id
        if user_id is None:
            message = "ход Leo идёт от имени человека"
            raise ValueError(message)
        claim = await self._parts.progress.claim(payload.run_id, user_id, 0)
        if claim is None:
            log.info("Ход Leo уже взят другим сегментом", run=payload.run_id)
            return
        await self._go(
            Attempt(
                claim.payload,
                claim.segment,
                claim.resumed_action_id,
                claim.checkpoint,
                resumed_clarification_id=claim.resumed_clarification_id,
            )
        )

    async def continue_run(self, payload: ContinuePayload) -> None:
        """Claim the next segment and go on from its durable checkpoint."""
        user_id = payload.user_id
        if user_id is None:
            message = "продолжение хода Leo без человека"
            raise ValueError(message)
        claim = await self._parts.progress.claim(payload.run_id, user_id, payload.expected_segment)
        if claim is None:
            self._parts.telemetry.metrics.segment_continued("closed")
            log.info("Сегмент хода Leo уже взят другим", run=payload.run_id)
            return
        self._parts.telemetry.metrics.segment_continued("claimed")
        try:
            last = await self._parts.run_log.last(payload.run_id)
        except REDIS_FAILURES as error:
            log.warning("Журнал продолжения хода Leo не прочитан", error_type=type(error).__name__)
            return
        attempt = Attempt(
            claim.payload, claim.segment, claim.resumed_action_id, claim.checkpoint,
            after=last.seq if last is not None else 0,
            resumed_clarification_id=claim.resumed_clarification_id,
        )  # fmt: skip
        try:
            await self._parts.fleet.renew([(user_id, payload.run_id)])
        except REDIS_FAILURES as error:
            log.warning(
                "Счёт продолжения хода Leo не восстановлен", error_type=type(error).__name__
            )
        await self._go(attempt)

    async def resume(self, resume: ResumePayload) -> None:
        """Take a paused run back once its card's action ended, and drive its epilogue."""
        claimed = await self._resumption.claim(resume)
        if isinstance(claimed, ResumeOutcome):
            await self._closer.lose(resume)
            return
        attempt = Attempt(
            claimed.payload, 1, resume.action_id, Checkpoint(), fresh_card_resume=True,
            after=claimed.after,
        )  # fmt: skip
        await self._go(attempt)

    async def resume_clarification(self, payload: ClarificationPayload) -> None:
        """Take a paused run back after the person answered its clarifying question."""
        claimed = await self._clarification_resumption.claim(payload)
        if isinstance(claimed, ResumeOutcome):
            user_id = payload.user_id
            if user_id is not None:
                await self._closer.lose_paused(user_id, payload.run_id, payload.thread_id)
            return
        attempt = Attempt(
            claimed.payload, 1, None, Checkpoint(), after=claimed.after,
            resumed_clarification_id=payload.clarification_id,
        )  # fmt: skip
        await self._go(attempt)

    async def _go(self, attempt: Attempt) -> None:
        payload = attempt.payload
        user_id = payload.scope().user_id
        if user_id is None:
            message = "ход Leo идёт от имени человека"
            raise ValueError(message)
        run = ActiveRun(payload.run_id, payload.thread_id, user_id)
        emitter = RunEmitter(SteadyLog(self._parts.run_log), payload.run_id, attempt.after)
        now = self._clock()
        determinism = (
            {} if payload.determinism is None else payload.determinism.model_dump(mode="json")
        )
        work = RunWork(watch=injection_watch(self._parts.ports, payload), determinism=determinism)
        if attempt.checkpoint.prepared:
            apply_state(attempt.checkpoint.work, work, attempt.checkpoint.pending)
        buffer = AnswerBuffer(emitter.text, self._monotonic())
        if attempt.checkpoint.prepared:
            buffer.restore(attempt.checkpoint.work.buffer_text)
        state = RunState(
            payload, turn_model_route(payload.route, self._parts.route), times_of(attempt, now),
            buffer, work, emitter,
        )  # fmt: skip
        telemetry, registry = self._parts.telemetry, self._parts.registry
        if attempt.segment == 1 and not attempt.fresh_resume:
            telemetry.picked(state.times)
        with telemetry.run(payload):
            registry.join(run)
            telemetry.metrics.active(registry.count)
            try:
                outcome: Ending | Handoff = await self._drive(state, run, attempt)
            except RunOverError:
                log.info("Ход Leo закончен до того, как его взял воркер")
                return
            except RunOwnershipLostError:
                log.warning("Сегмент хода Leo потерял право продолжать", run=payload.run_id)
                return
            except Exception:
                log.exception("Ход Leo упал")
                outcome = failed(RunFailure.FAILED)
            finally:
                registry.leave(run)
                telemetry.metrics.active(registry.count)
            if run.lost:
                log.warning("Ход Leo потерял аренду: конец записал обход")
                await self._parts.frames.forget(payload.run_id)
                return
            if isinstance(outcome, Handoff):
                await handoff(self._parts, self._tasks, attempt, outcome.reason)
                return
            await finish_run(
                self._parts, state, outcome,
                resumed=attempt.resumed, clock=self._clock,
            )  # fmt: skip

    async def _drive(self, state: RunState, run: ActiveRun, attempt: Attempt) -> Ending | Handoff:
        if state.route is None:
            log.error("Ход Leo без модели: нет маршрута studio и не задан AGENT_STANDARD_MODEL")
            return failed(RunFailure.MODEL_UNAVAILABLE)
        early = await self._early_end(state.payload)
        if early is not None:
            return early
        steps, graph = RunSteps(self._parts, state, attempt, self._monotonic), self._parts.graph
        payload = state.payload
        if attempt.fresh_card_resume:
            frame = resume_turn(graph, steps, payload.run_id, UUID(str(attempt.resumed_action_id)))
        elif attempt.resumed_clarification_id is not None and not attempt.checkpoint.prepared:
            ref = PauseRef.of(PauseKind.CLARIFICATION, attempt.resumed_clarification_id)
            frame = resume_turn(graph, steps, payload.run_id, ref)
        else:
            if attempt.segment > 1 or attempt.resumed:
                await self._parts.frames.forget(payload.run_id)
            frame = run_turn(graph, steps, payload.run_id, payload.model_dump(mode="json"))
        work = asyncio.create_task(frame, name="agent-turn")
        run.work = work
        return await self._outcome(state, work)

    async def _early_end(self, payload: TurnPayload) -> Ending | None:
        """A run stopped before it began/continued, or whose thread another run holds."""
        leases = self._parts.leases
        if payload.run_id in await leases.stops_asked([payload.run_id]):
            return stopped()
        lost = await leases.renew([(payload.thread_id, payload.run_id)])
        if lost and not await leases.take(payload.thread_id, payload.run_id):
            return stopped()
        return None

    async def _outcome(  # noqa: PLR0911 — каждый исход модели свой
        self, state: RunState, work: asyncio.Task[TurnAnswer]
    ) -> Ending | Handoff:
        del state
        try:
            kept = await asyncio.wait_for(work, SEGMENT_HARD.total_seconds())
        except TimeoutError:
            log.warning("Сегмент хода Leo не уложился в жёсткий срок")
            return Handoff("segment_deadline")
        except SegmentBoundaryError:
            return Handoff("segment_budget")
        except PauseRestoredError as restored:
            return restored_pause(restored.action_id, clarification=restored.clarification)
        except RunOwnershipLostError:
            raise
        except (EmptyAnswerError, ModelStalledError, AiCallError) as error:
            reason = failure_of(error)
            log.warning(
                "Ход Leo: сбой модели",
                reason=reason.value,
                failure=error.failure.value if isinstance(error, AiCallError) else None,
            )
            return failed(reason)
        except ThreadGoneError:
            return cancelled()
        except asyncio.CancelledError:
            current = asyncio.current_task()
            if work.cancelled() and current is not None and current.cancelling() == 0:
                return stopped()
            raise
        if (ending := pause_ending(kept)) is not None:
            return ending
        return answered(truncated=kept.truncated)
