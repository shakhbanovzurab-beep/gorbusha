"""The durable checkpoint of a run segment (Leo §5.3, §11.1).

A checkpoint is plain JSON kept in `agent_run_progress` between worker segments. It holds
the run's work so far — its answers' numbers, steps, sources, actions, determinism and
dedupe fingerprints — and, while a model round waits for its tools, that round's answer.
The conversation's content lives in `agent_messages`; the row keeps only what the worker
needs to go on: no prompt, no tool result text, no wrapper token.
"""

from datetime import datetime
from decimal import Decimal
from typing import cast
from uuid import UUID

from pydantic import BaseModel, Field, JsonValue

from gorbusha.core.agent_tools.context import Taint
from gorbusha.core.agent_tools.sources import SourceKind, SourceRef
from gorbusha.core.ai.requests import ToolCall
from gorbusha.core.ai.results import Unit, Usage
from gorbusha.features.agent.application.run_progress_state import ProgressState
from gorbusha.features.agent.application.run_work import RunWork, Step
from gorbusha.features.agent.domain.determinism import plain
from gorbusha.features.agent.domain.sources import SourceLedger
from gorbusha.features.agent.domain.task_plan import TaskPlan
from gorbusha.features.agent.infrastructure.turn_graph import ModelAnswer


class UsageState(BaseModel):
    """The usage numbers of one model call, JSON-safe."""

    input_tokens: int = 0
    cached_tokens: int = 0
    output_tokens: int = 0
    input_audio_tokens: int = 0
    output_audio_tokens: int = 0
    input_image_tokens: int = 0
    output_image_tokens: int = 0
    units: Decimal = Decimal(0)
    unit: str | None = None
    reported_cost_usd: Decimal | None = None

    @classmethod
    def of(cls, usage: Usage) -> UsageState:
        """The state of a usage value."""
        values = {name: getattr(usage, name) for name in cls.model_fields}
        if values.get("unit") is not None:
            values["unit"] = getattr(values["unit"], "value", values["unit"])
        return cls(**values)

    def usage(self) -> Usage:
        """The usage value back."""
        unit = None if self.unit is None else Unit(self.unit)
        return Usage(
            input_tokens=self.input_tokens, cached_tokens=self.cached_tokens,
            output_tokens=self.output_tokens, input_audio_tokens=self.input_audio_tokens,
            output_audio_tokens=self.output_audio_tokens,
            input_image_tokens=self.input_image_tokens,
            output_image_tokens=self.output_image_tokens, units=self.units, unit=unit,
            reported_cost_usd=self.reported_cost_usd,
        )  # fmt: skip


class CallState(BaseModel):
    """One tool call of the model's answer, as the wire carried it."""

    call_id: str
    name: str
    arguments: str


class AnswerState(BaseModel):
    """One model round: its facts; text and calls are kept only for a pending round."""

    finish_reason: str | None = None
    usage: UsageState | None = None
    first_token_ms: int | None = None
    model: str | None = None
    upstream: str | None = None
    text: str = ""
    tool_calls: list[CallState] = Field(default_factory=list)

    @classmethod
    def of(cls, answer: ModelAnswer, *, full: bool) -> AnswerState:
        """The state of an answer; `full` keeps its text and calls (a pending round)."""
        return cls(
            finish_reason=answer.finish_reason,
            usage=None if answer.usage is None else UsageState.of(answer.usage),
            first_token_ms=answer.first_token_ms, model=answer.model,
            upstream=answer.upstream,
            text=answer.text if full else "",
            tool_calls=[] if not full else [
                CallState(call_id=call.call_id, name=call.name, arguments=call.arguments)
                for call in answer.tool_calls
            ],
        )  # fmt: skip

    def answer(self) -> ModelAnswer:
        """The answer back."""
        calls = tuple(ToolCall(call.call_id, call.name, call.arguments) for call in self.tool_calls)
        return ModelAnswer(
            self.text, self.finish_reason, None if self.usage is None else self.usage.usage(),
            self.first_token_ms, self.model, calls, self.upstream,
        )  # fmt: skip


class StepState(BaseModel):
    """A step as the answer and the stream keep it."""

    seq: int
    activity: str
    detail: str | None = None
    status: str
    duration_ms: int
    code: str | None = None

    @classmethod
    def of(cls, step: Step) -> StepState:
        """The state of a step."""
        return cls(
            seq=step.seq, activity=step.activity, detail=step.detail, status=step.status,
            duration_ms=step.duration_ms, code=step.code,
        )  # fmt: skip

    def step(self) -> Step:
        """The step back."""
        return Step(self.seq, self.activity, self.detail, self.status, self.duration_ms, self.code)


class SourceState(BaseModel):
    """A numbered source of the run."""

    kind: str
    id: str
    title: str
    org_id: str | None = None
    locator: str | None = None
    quote: str = ""

    @classmethod
    def of(cls, ref: SourceRef) -> SourceState:
        """The state of a source reference."""
        return cls(
            kind=ref.kind.value, id=ref.id, title=ref.title,
            org_id=None if ref.org_id is None else str(ref.org_id),
            locator=ref.locator, quote=ref.quote,
        )  # fmt: skip

    def ref(self) -> SourceRef:
        """The reference back."""
        return SourceRef(
            SourceKind(self.kind), self.id, self.title,
            None if self.org_id is None else UUID(self.org_id), self.locator, self.quote,
        )  # fmt: skip


class RecalledState(BaseModel):
    """What memory recalled for the question, so a later segment builds the same request."""

    text: str
    tainting: list[tuple[str, str]] = Field(default_factory=list)
    on: bool = True


class WorkState(BaseModel):
    """A run's work in this phase, as its checkpoint keeps it."""

    taint: int = 0
    taint_sources: list[str] = Field(default_factory=list)
    proposed: str | None = None
    clarification: str | None = None
    cards: list[str] = Field(default_factory=list)
    done: list[str] = Field(default_factory=list)
    artifacts: list[dict[str, JsonValue]] = Field(default_factory=list)
    answers: list[AnswerState] = Field(default_factory=list)
    steps: list[StepState] = Field(default_factory=list)
    sources: list[SourceState] = Field(default_factory=list)
    determinism: dict[str, JsonValue] = Field(default_factory=dict)
    tool_sequence: list[str] = Field(default_factory=list)
    result_refs: dict[str, str] = Field(default_factory=dict)
    rounds_before: int = 0
    calls_before: int = 0
    calls_count: int = 0
    tool_rounds: int = 0
    seen_calls: list[str] = Field(default_factory=list)
    read_calls: dict[str, str] = Field(default_factory=dict)
    read_call_ids: dict[str, str] = Field(default_factory=dict)
    plan: dict[str, JsonValue] | None = None
    explored_reads: list[str] = Field(default_factory=list)
    progress_count: int = 0
    stalled_rounds: int = 0
    completed_by: str | None = None
    last_row_at: datetime | None = None
    buffer_text: str = ""


class PendingRound(BaseModel):
    """A model round whose answer is kept, waiting for its tools to finish."""

    answer: AnswerState


class TimeState(BaseModel):
    """The run's accumulated times, so a segment handoff does not lose them."""

    began: datetime | None = None
    picked_up: datetime | None = None
    model_ms: int = 0
    tools_ms: int = 0


class Checkpoint(BaseModel):
    """Everything a worker needs to continue one run."""

    prepared: bool = False
    work: WorkState = Field(default_factory=WorkState)
    pending: PendingRound | None = None
    recalled: RecalledState | None = None
    routing: dict[str, JsonValue] | None = None
    times: TimeState = Field(default_factory=TimeState)


def state_of(work: RunWork, *, buffer_text: str) -> WorkState:
    """The work as a checkpoint keeps it; pending answers are kept whole by the caller."""
    return WorkState(
        taint=int(work.taint),
        taint_sources=list(work.taint_sources),
        proposed=None if work.proposed is None else str(work.proposed),
        clarification=None if work.clarification is None else str(work.clarification),
        cards=[str(card) for card in work.cards],
        done=[str(card) for card in work.done],
        artifacts=[dict(artifact) for artifact in work.artifacts],
        answers=[AnswerState.of(answer, full=False) for answer in work.answers],
        steps=[StepState.of(step) for step in work.steps],
        sources=[SourceState.of(source) for source in work.sources.sources],
        determinism=cast("dict[str, JsonValue]", plain(work.determinism)),
        tool_sequence=list(work.tool_sequence),
        result_refs=dict(work.result_refs),
        rounds_before=work.rounds_before,
        calls_before=work.calls_before,
        calls_count=work.calls_count,
        tool_rounds=work.tool_rounds,
        seen_calls=sorted(work.seen_calls),
        read_calls=dict(work.read_calls),
        read_call_ids=dict(work.read_call_ids),
        plan=None if work.progress.plan is None else work.progress.plan.to_dict(),
        explored_reads=sorted(work.progress.explored_reads),
        progress_count=work.progress.progress_count,
        stalled_rounds=work.progress.stalled_rounds,
        completed_by=work.progress.completed_by,
        last_row_at=work.last_row_at,
        buffer_text=buffer_text,
    )


def apply_state(
    state: WorkState, work: RunWork, pending: PendingRound | None
) -> ModelAnswer | None:
    """Restore the work from its state; the pending round's answer when one waits for tools."""
    work.taint = Taint(state.taint)
    work.taint_sources = list(state.taint_sources)
    work.proposed = None if state.proposed is None else UUID(state.proposed)
    work.clarification = None if state.clarification is None else UUID(state.clarification)
    work.cards = [UUID(card) for card in state.cards]
    work.done = [UUID(card) for card in state.done]
    work.artifacts = [dict(artifact) for artifact in state.artifacts]
    work.answers = [answer.answer() for answer in state.answers]
    work.rounds = []
    work.steps = [step.step() for step in state.steps]
    work.opened = max((step.seq for step in work.steps), default=0)
    work.sources = SourceLedger(tuple(source.ref() for source in state.sources))
    work.determinism = dict(state.determinism)
    work.tool_sequence = list(state.tool_sequence)
    work.result_refs = dict(state.result_refs)
    work.rounds_before, work.calls_before = state.rounds_before, state.calls_before
    work.calls_count, work.tool_rounds = state.calls_count, state.tool_rounds
    work.seen_calls = set(state.seen_calls)
    work.read_calls = dict(state.read_calls)
    work.read_call_ids = dict(state.read_call_ids)
    work.progress = ProgressState(
        plan=None if state.plan is None else TaskPlan.from_dict(state.plan),
        explored_reads=set(state.explored_reads),
        progress_count=state.progress_count,
        stalled_rounds=state.stalled_rounds,
        completed_by=state.completed_by,
    )
    work.last_row_at = state.last_row_at
    if pending is None:
        return None
    replay = pending.answer.answer()
    if work.answers:
        work.answers[-1] = replay
    else:
        work.answers.append(replay)
    return replay
