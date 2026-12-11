"""Memory's tasks: a turn's admission after `agent.turn.completed` (step 5), the embedding pass
of the database, once a minute (step 4), a person's summary rewritten in the background (step 7),
a meeting's recollection after its first notes (step 9), and the day's upkeep on a
cursor every ten minutes, the hourly settling of erasure marks and the hourly check of the
switch's invariant (step 8).

A fact written without a vector is recalled from the next minute on; a pass lost or repeated
changes nothing the next one would not, since a vector lands only on a fact still waiting for
one.
"""

from datetime import datetime, timedelta
from typing import Final, Protocol
from uuid import UUID

from gorbusha.core.ai.errors import AiCallError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.schedule.jobs import PeriodicJob
from gorbusha.core.tasks.declaration import (
    MAX_DELIVERIES,
    NO_RETRY,
    TRANSIENT_FAILURES,
    RetryPolicy,
    TaskDeclaration,
    TaskHandler,
    TaskKind,
)
from gorbusha.core.tasks.payloads import ScopedTaskPayload
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.features.memory.application.departures import Departures
from gorbusha.features.memory.application.embedding_pass import EmbeddingPass
from gorbusha.features.memory.application.forgetting import Forgetting
from gorbusha.features.memory.application.invariants import MemoryInvariants
from gorbusha.features.memory.application.meeting_recollection import MeetingRecollection
from gorbusha.features.memory.application.summaries import Summaries, SummaryQueue
from gorbusha.features.memory.application.turn_admission import TurnAdmission
from gorbusha.features.memory.application.upkeep import Upkeep
from gorbusha.features.memory.infrastructure.metrics import SummaryTrigger


class TurnTask(ScopedTaskPayload):
    """One finished turn of a person, and when it ended (none in tasks queued before step 11)."""

    run_id: UUID
    ended_at: datetime | None = None


# Сбой поставщика модели — тоже повод повторить: запись приёма идемпотентна по прогону.
ADMIT_TURN: Final = TaskDeclaration(
    name="memory.admit_turn",
    queue=TaskQueue.DEFAULT,
    payload=TurnTask,
    deadline=timedelta(minutes=3),
    retry=RetryPolicy(MAX_DELIVERIES, (*TRANSIENT_FAILURES, AiCallError)),
)


class SummaryTask(ScopedTaskPayload):
    """A person's summary to rewrite, and why."""

    trigger: SummaryTrigger


class MeetingTask(ScopedTaskPayload):
    """One meeting of its owner, with its first notes."""

    meeting_id: UUID


# Сбой поставщика модели — повод повторить: запись воспоминаний идемпотентна по встрече.
RECOLLECT: Final = TaskDeclaration(
    name="memory.recollect_meeting",
    queue=TaskQueue.DEFAULT,
    payload=MeetingTask,
    deadline=timedelta(minutes=3),
    retry=RetryPolicy(MAX_DELIVERIES, (*TRANSIENT_FAILURES, AiCallError)),
)
# Сводка, не написанная из-за модели, ждёт следующего открытия: повторяется только сбой связи.
WRITE_SUMMARY: Final = TaskDeclaration(
    name="memory.write_summary",
    queue=TaskQueue.DEFAULT,
    payload=SummaryTask,
    deadline=timedelta(minutes=3),
    retry=RetryPolicy(MAX_DELIVERIES, TRANSIENT_FAILURES),
)
EMBED_WAITING: Final = TaskDeclaration(
    name="memory.embed_waiting",
    queue=TaskQueue.DEFAULT,
    payload=ScopedTaskPayload,
    deadline=timedelta(minutes=2),
    retry=NO_RETRY,
    kind=TaskKind.TICK,
)
UPKEEP: Final = TaskDeclaration(
    name="memory.upkeep",
    queue=TaskQueue.DEFAULT,
    payload=ScopedTaskPayload,
    deadline=timedelta(minutes=8),
    retry=NO_RETRY,
    kind=TaskKind.TICK,
)
SETTLE_MARKS: Final = TaskDeclaration(
    name="memory.settle_marks",
    queue=TaskQueue.DEFAULT,
    payload=ScopedTaskPayload,
    deadline=timedelta(minutes=10),
    retry=NO_RETRY,
    kind=TaskKind.TICK,
)
CHECK_INVARIANT: Final = TaskDeclaration(
    name="memory.check_invariant",
    queue=TaskQueue.DEFAULT,
    payload=ScopedTaskPayload,
    deadline=timedelta(minutes=2),
    retry=NO_RETRY,
    kind=TaskKind.TICK,
)
# Забытое, отклонённое и заменённое стирается, как только его уже нельзя вернуть (MM-D9).
DELETE_ENDED: Final = TaskDeclaration(
    name="memory.delete_ended",
    queue=TaskQueue.DEFAULT,
    payload=ScopedTaskPayload,
    deadline=timedelta(minutes=10),
    retry=NO_RETRY,
    kind=TaskKind.TICK,
)
PERIODIC_JOBS: Final = (
    PeriodicJob(EMBED_WAITING, every=timedelta(minutes=1)),
    PeriodicJob(UPKEEP, every=timedelta(minutes=10)),
    PeriodicJob(SETTLE_MARKS, every=timedelta(hours=1)),
    PeriodicJob(CHECK_INVARIANT, every=timedelta(hours=1)),
    PeriodicJob(DELETE_ENDED, every=timedelta(hours=1)),
)


def embedding_tick(embedding: EmbeddingPass) -> TaskHandler[ScopedTaskPayload]:
    """The pass of the database."""

    async def embed(payload: ScopedTaskPayload) -> None:
        await embedding.run()

    return TaskHandler(EMBED_WAITING, embed)


def turn_admission(admission: TurnAdmission) -> TaskHandler[TurnTask]:
    """The admission of the payload's turn."""

    async def admit(payload: TurnTask) -> None:
        if payload.user_id is not None:
            await admission.admit(payload.user_id, payload.run_id, payload.ended_at)

    return TaskHandler(ADMIT_TURN, admit)


class SummarySender(Protocol):
    """Sends a summary's rewrite to its queue."""

    async def send(self, task: TaskDeclaration[SummaryTask], payload: SummaryTask) -> str:
        """Queue the task; its id."""
        ...


def summary_queue(sender: SummarySender) -> SummaryQueue:
    """How the summaries queue a rewrite."""

    async def queue(scope: TenancyScope, trigger: SummaryTrigger) -> None:
        payload = SummaryTask(user_id=scope.user_id, trigger=trigger)
        await sender.send(WRITE_SUMMARY, payload)

    return queue


def summary_writes(summaries: Summaries) -> TaskHandler[SummaryTask]:
    """The rewrite of the payload's summary."""

    async def write(payload: SummaryTask) -> None:
        if payload.user_id is not None:
            await summaries.write(payload.scope(), payload.trigger)

    return TaskHandler(WRITE_SUMMARY, write)


def meeting_recollection(recollection: MeetingRecollection) -> TaskHandler[MeetingTask]:
    """The recollection of the payload's meeting."""

    async def recollect(payload: MeetingTask) -> None:
        if payload.user_id is not None:
            await recollection.recollect(payload.user_id, payload.meeting_id)

    return TaskHandler(RECOLLECT, recollect)


def upkeep_ticks(
    upkeep: Upkeep, departures: Departures, hourly: tuple[MemoryInvariants, Forgetting]
) -> tuple[TaskHandler[ScopedTaskPayload], ...]:
    """The upkeep's day, the settling of marks, the invariant's check of the database and the
    deletion of what was forgotten."""
    invariant, forgetting = hourly

    async def tend(payload: ScopedTaskPayload) -> None:
        await upkeep.run()

    async def settle(payload: ScopedTaskPayload) -> None:
        await departures.settle()

    async def check(payload: ScopedTaskPayload) -> None:
        await invariant.check()

    async def let_go(payload: ScopedTaskPayload) -> None:
        await forgetting.tidy()

    return (
        TaskHandler(UPKEEP, tend),
        TaskHandler(SETTLE_MARKS, settle),
        TaskHandler(CHECK_INVARIANT, check),
        TaskHandler(DELETE_ENDED, let_go),
    )
