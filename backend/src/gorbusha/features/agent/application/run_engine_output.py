"""How a worker segment ends, hands over, or records the run's one end (Leo §5.3, §11.1)."""

from collections.abc import Callable
from datetime import datetime, timedelta
from uuid import UUID

import structlog

from gorbusha.core.ai.errors import AiCallError, AiFailure
from gorbusha.core.kv.connection import REDIS_FAILURES
from gorbusha.core.tasks.errors import TaskQueueUnavailableError
from gorbusha.features.agent.application.model_stream import EmptyAnswerError, ModelStalledError
from gorbusha.features.agent.application.run_continuation import (
    CONTINUE_RUN,
    Attempt,
    ContinuePayload,
    ContinueQueue,
)
from gorbusha.features.agent.application.run_end import record_end
from gorbusha.features.agent.application.run_engine_parts import EngineParts
from gorbusha.features.agent.application.run_steps_types import RunState
from gorbusha.features.agent.application.run_telemetry import TurnTimes
from gorbusha.features.agent.application.turn_task import TurnPayload
from gorbusha.features.agent.domain.determinism import text_digest
from gorbusha.features.agent.domain.endings import Ending, paused
from gorbusha.features.agent.domain.runs import PAUSED_LOG, RunFailure, RunStatus
from gorbusha.features.agent.infrastructure.turn_graph import TurnAnswer

log = structlog.stdlib.get_logger(__name__)


class Handoff:
    """The segment ends without ending the run: the next segment continues it."""

    def __init__(self, reason: str) -> None:
        self.reason = reason


def pause_ending(kept: TurnAnswer) -> Ending | None:
    """The pause a model round stopped on, either a card or a clarifying question."""
    if kept.paused is None:
        return None
    if kept.clarification:
        return paused(clarification_id=kept.paused)
    return paused(kept.paused)


def restored_pause(identifier: object, *, clarification: bool) -> Ending:
    """The pause reconstructed from a restored pending round."""
    if clarification:
        return paused(clarification_id=UUID(str(identifier)))
    return paused(UUID(str(identifier)))


def times_of(attempt: Attempt, now: datetime) -> TurnTimes:
    """The run's accumulated times from its checkpoint, or this segment's fresh start."""
    saved = attempt.checkpoint.times
    if attempt.checkpoint.prepared and saved.began is not None:
        return TurnTimes(
            saved.began,
            saved.picked_up or now,
            timedelta(milliseconds=saved.model_ms),
            timedelta(milliseconds=saved.tools_ms),
        )
    began = now if attempt.fresh_resume else attempt.payload.started_at
    return TurnTimes(began=began, picked_up=now)


async def handoff(
    parts: EngineParts,
    tasks: ContinueQueue | None,
    attempt: Attempt,
    reason: str,
) -> None:
    """Hand the run to the next segment; the sweep repeats it if the queue is silent."""
    payload = attempt.payload
    parts.telemetry.metrics.segment_handoff(reason)
    await parts.frames.forget(payload.run_id)
    log.info(
        "Сегмент хода Leo передан следующему",
        run=payload.run_id,
        segment=attempt.segment,
        reason=reason,
    )
    if tasks is None:
        log.warning("Очередь продолжения хода Leo не подключена", run=payload.run_id)
        return
    next_payload = ContinuePayload(
        user_id=payload.user_id, run_id=payload.run_id,
        thread_id=payload.thread_id, expected_segment=attempt.segment,
    )  # fmt: skip
    try:
        await tasks.send(CONTINUE_RUN, next_payload)
    except (*REDIS_FAILURES, TaskQueueUnavailableError) as error:
        log.warning(
            "Продолжение хода Leo не передано; его повторит обход",
            error_type=type(error).__name__,
        )


async def finish_run(
    parts: EngineParts,
    state: RunState,
    ending: Ending,
    *,
    resumed: bool,
    clock: Callable[[], datetime],
) -> None:
    """Record the run's one end, write its stream's end, release the lease and the count."""
    payload, times = state.payload, state.times
    text = state.buffer.text
    answer = state.work.total(text)
    await state.work.settle_judgements()
    log.info(
        "Leo: ход закончен",
        status=ending.status.value,
        outcome=ending.code,
        rounds=state.work.round_number,
        tool_sequence=state.work.tool_sequence,
        answer_sha256=text_digest(text),
    )
    now = clock()
    recorded: Ending | None = None
    try:
        recorded = await record_end(
            (parts.transactions, parts.outbox),
            payload,
            (ending, text, answer),
            (times, now, resumed),
            state.work,
        )
        if recorded is not None:
            parts.telemetry.ended(payload, (recorded, answer), times, now)
            if recorded.status is not RunStatus.PAUSED:
                offer = state.work.offer
                parts.routing.ended(payload, offer)
                loaded = () if offer is None else offer.loaded
                parts.telemetry.metrics.work.worked(state.work.round_number, loaded)
            await state.emitter.emit(*recorded.terminal(payload.reply_id))
            if recorded.status is RunStatus.PAUSED:
                await parts.run_log.hold(payload.run_id, PAUSED_LOG)
    except REDIS_FAILURES as error:
        log.warning("Конец хода Leo не попал в журнал", error_type=type(error).__name__)
    finally:
        if recorded is None or recorded.status is not RunStatus.PAUSED:
            await parts.frames.forget(payload.run_id)
        await release(parts, payload)


async def release(parts: EngineParts, payload: TurnPayload) -> None:
    """Give back the thread's lease and the fleet count."""
    user_id = payload.scope().user_id
    try:
        await parts.leases.release(payload.thread_id, payload.run_id)
        if user_id is not None:
            await parts.fleet.release(user_id, payload.run_id)
    except REDIS_FAILURES as error:
        log.warning("Аренда хода Leo не снята", error_type=type(error).__name__)


AI_FAILURES = {
    AiFailure.DEADLINE_EXCEEDED: RunFailure.MODEL_TIMEOUT,
    AiFailure.RATE_LIMITED: RunFailure.MODEL_RATE_LIMITED,
    AiFailure.CONTEXT_LENGTH_EXCEEDED: RunFailure.MODEL_CONTEXT_EXCEEDED,
    AiFailure.INPUT_TOO_LARGE: RunFailure.MODEL_CONTEXT_EXCEEDED,
    AiFailure.CONTENT_REFUSED: RunFailure.MODEL_REFUSED,
    AiFailure.PROVIDER_ERROR: RunFailure.MODEL_ERROR,
    AiFailure.SPEND_LIMIT: RunFailure.SPEND_LIMIT,
    AiFailure.CONSENT_REQUIRED: RunFailure.CONSENT_REQUIRED,
}


def failure_of(error: Exception) -> RunFailure:
    """The run failure a model-call failure means for the person."""
    if isinstance(error, EmptyAnswerError):
        return RunFailure.MODEL_EMPTY
    if isinstance(error, ModelStalledError):
        return RunFailure.MODEL_TIMEOUT
    if isinstance(error, AiCallError):
        return AI_FAILURES.get(error.failure, RunFailure.MODEL_UNAVAILABLE)
    return RunFailure.MODEL_ERROR
