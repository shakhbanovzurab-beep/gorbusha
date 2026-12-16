"""Continuing a long turn in a fresh worker segment (Leo §5.3, §11.1).

A segment hands the run to the next task when its time or round budget is spent, and the lost
run sweep sends the same task when a worker died. The payload carries only the run and the
segment it expects to follow; the terms, checkpoint and resumed action are the database's
progress row, and the conditional claim makes exactly one delivery run.
"""

from dataclasses import dataclass
from typing import Final, Protocol
from uuid import UUID

from gorbusha.core.tasks.declaration import NO_RETRY, TaskDeclaration
from gorbusha.core.tasks.payloads import ScopedTaskPayload
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.features.agent.application.run_checkpoint import Checkpoint
from gorbusha.features.agent.application.turn_task import TurnPayload
from gorbusha.features.agent.domain.runs import SEGMENT_TASK_DEADLINE


class ContinuePayload(ScopedTaskPayload):
    """The next segment of a running turn and the segment it follows."""

    run_id: UUID
    thread_id: UUID
    expected_segment: int


CONTINUE_RUN: Final = TaskDeclaration(
    name="agent.continue_run",
    queue=TaskQueue.AGENT,
    payload=ContinuePayload,
    deadline=SEGMENT_TASK_DEADLINE,
    retry=NO_RETRY,
)


class ContinueQueue(Protocol):
    """Sends the next segment of a run to the `agent` queue."""

    async def send(self, task: TaskDeclaration[ContinuePayload], payload: ContinuePayload) -> str:
        """Queue the continuation; its task id."""
        ...


@dataclass(frozen=True, slots=True)
class Attempt:
    """One worker segment of a run: its terms and the state it starts from."""

    payload: TurnPayload
    segment: int
    resumed_action_id: UUID | None
    checkpoint: Checkpoint
    fresh_card_resume: bool = False
    after: int = 1
