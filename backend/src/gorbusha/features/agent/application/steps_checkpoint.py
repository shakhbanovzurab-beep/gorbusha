"""Saving and restoring a segment's checkpoint around `RunSteps` (Leo §5.3, §11.1).

The checkpoint is written after every model answer with tools (pending its tools) and in
the transaction that writes a completed round's rows. A later segment restores
the work, rebuilds the model request from the database with the remembered recall block and
the run's saved messages, and restores the toolsets' offer; the pending round resumes its
tools without asking the model again.
"""

from dataclasses import dataclass
from typing import Final, cast

from pydantic import JsonValue

from gorbusha.core.agent_tools.provenance import Provenance
from gorbusha.core.ai.requests import ChatMessage, ChatRequest
from gorbusha.features.agent.application.run_checkpoint import (
    AnswerState,
    Checkpoint,
    PendingRound,
    RecalledState,
    TimeState,
    state_of,
)
from gorbusha.features.agent.application.run_engine_parts import EngineParts
from gorbusha.features.agent.application.run_journal import save_round, saved_messages
from gorbusha.features.agent.application.run_steps_types import RunState
from gorbusha.features.agent.application.run_telemetry import TurnTimes
from gorbusha.features.agent.application.run_work import Round
from gorbusha.features.agent.application.tool_offer import TurnOffer
from gorbusha.features.agent.application.turn_task import TurnPayload
from gorbusha.features.agent.domain.budgets import Segment, estimate_tokens
from gorbusha.features.agent.domain.memory_text import MemoryBlock
from gorbusha.features.agent.domain.runs import SEGMENT_SOFT
from gorbusha.features.agent.infrastructure.turn_graph import ModelAnswer

MILLIS: Final = 1_000


class RunOwnershipLostError(Exception):
    """Another segment or the sweep took the run: this worker writes nothing more."""


class SegmentBoundaryError(Exception):
    """The segment's work is done for now; the run continues in a fresh segment."""


class PauseRestoredError(Exception):
    """A resumed pending round already proposed a card; pause on it."""

    def __init__(self, action_id: object, *, clarification: bool = False) -> None:
        super().__init__(str(action_id))
        self.action_id = action_id
        self.clarification = clarification


@dataclass(frozen=True, slots=True)
class Restored:
    """The request and tools a continued segment starts from."""

    request: ChatRequest
    offer: TurnOffer
    messages: tuple[ChatMessage, ...]
    recalled: RecalledState | None


def times_state(times: TurnTimes) -> TimeState:
    """The run's accumulated times as the checkpoint keeps them."""
    return TimeState(
        began=times.began,
        picked_up=times.picked_up,
        model_ms=int(times.model.total_seconds() * MILLIS),
        tools_ms=int(times.tools.total_seconds() * MILLIS),
    )


def checkpoint_of(
    run: RunState,
    *,
    recalled: RecalledState | None,
    pending: ModelAnswer | None = None,
) -> Checkpoint:
    """Build the checkpoint of the run's current state."""
    work = run.work
    return Checkpoint(
        prepared=True,
        work=state_of(work, buffer_text=run.buffer.text),
        pending=None
        if pending is None
        else PendingRound(answer=AnswerState.of(pending, full=True)),
        recalled=recalled,
        routing=cast(
            "dict[str, JsonValue] | None",
            work.offer.routing() if work.offer is not None else None,
        ),
        times=times_state(run.times),
    )


async def save_checkpoint(
    parts: EngineParts,
    run: RunState,
    segment: int,
    *,
    recalled: RecalledState | None,
    pending: ModelAnswer | None = None,
) -> None:
    """Persist the current state if this segment still owns the run."""
    state = checkpoint_of(run, recalled=recalled, pending=pending)
    user_id = run.payload.user_id
    if user_id is None:
        message = "чекпойнт хода Leo без человека"
        raise ValueError(message)
    if not await parts.progress.save(run.payload.run_id, user_id, segment, state):
        raise RunOwnershipLostError


async def save_round_checkpoint(
    parts: EngineParts,
    run: RunState,
    segment: int,
    data: Round,
    *,
    recalled: RecalledState | None,
) -> None:
    """Write the round's rows and its checkpoint in one transaction."""
    work = run.work
    checkpoint = lambda: checkpoint_of(run, recalled=recalled)  # noqa: E731
    if not await save_round(
        parts.transactions, run.payload, data, work, checkpoint, segment=segment
    ):
        raise RunOwnershipLostError


def recalled_of(block: MemoryBlock) -> RecalledState:
    """The recalled memory block as the checkpoint keeps it."""
    return RecalledState(
        text=block.text,
        tainting=[(provenance.value, text) for provenance, text in block.tainting],
        on=block.on,
    )


def block_of(recalled: RecalledState | None) -> MemoryBlock | None:
    """The recalled memory block back."""
    if recalled is None:
        return None
    return MemoryBlock(
        recalled.text,
        tuple((Provenance(value), text) for value, text in recalled.tainting),
        on=recalled.on,
    )


def labels_of(recalled: RecalledState | None) -> list[tuple[Provenance, str]]:
    """The tainting labels of the recalled block."""
    if recalled is None:
        return []
    return [(Provenance(value), text) for value, text in recalled.tainting]


async def restore_attempt(
    parts: EngineParts,
    payload: TurnPayload,
    state: Checkpoint,
    sizes: dict[Segment, int],
    labels: list[tuple[Provenance, str]],
) -> Restored:
    """Read the context, toolsets and saved conversation for a continued segment."""
    async with parts.transactions.begin(payload.scope(), read_only=True) as session:
        prepared = await parts.context.prepare(session, payload, sizes, labels, recall=False)
        request = parts.context.build(prepared, block_of(state.recalled))
        offer = await parts.routing.offer(session, payload)
        messages = await saved_messages(session, payload)
    offer.restore(state.routing or {})
    labels.extend(labels_of(state.recalled))
    if state.recalled is not None:
        sizes[Segment.VOLATILE] = sizes.get(Segment.VOLATILE, 0) + estimate_tokens(
            state.recalled.text
        )
    return Restored(request, offer, messages, state.recalled)


def segment_expired(started: float, now: float) -> bool:
    """Whether the segment used its soft time budget before the next model round."""
    return now - started >= SEGMENT_SOFT.total_seconds()
