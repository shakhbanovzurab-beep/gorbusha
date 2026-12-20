"""What a run did besides its answer's text: its rounds, steps, sources and taint (step 6).

The engine keeps it while the run goes on, so a run stopped or failed midway still records the
steps the person saw, the rounds the model saw and the sources it numbered. A round is the
model's message — the text it wrote before calling tools and the calls — and each call's answer
as the model read it. The run's taint only grows (Leo §7.4); its wrapper boundary is random per
run. A run resumed after its card goes on from what it did before: its rounds keep counting,
its steps and sources keep their numbers, its taint stays where it was.
"""

import asyncio
import secrets
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Final
from uuid import UUID

from pydantic import JsonValue

from gorbusha.core.agent_tools.context import Taint
from gorbusha.core.agent_tools.sources import SourceRef
from gorbusha.core.agent_tools.spec import ToolEffect
from gorbusha.core.ai.requests import ChatMessage, Role, ToolCall
from gorbusha.core.ai.results import Usage
from gorbusha.features.agent.application.injection_watch import CONTEXT_TOOL, InjectionWatch
from gorbusha.features.agent.application.run_progress_state import ProgressState
from gorbusha.features.agent.application.tool_offer import TurnOffer
from gorbusha.features.agent.domain.call_keys import call_fingerprint
from gorbusha.features.agent.domain.sources import SourceLedger
from gorbusha.features.agent.domain.wrapper import BOUNDARY_BYTES, Label, boundary, taint_after
from gorbusha.features.agent.infrastructure.turn_graph import ModelAnswer

DETAIL_MAX: Final = 80


@dataclass(frozen=True, slots=True)
class CallAnswer:
    """What the model read back for one call, and the stored whole result, if kept."""

    call_id: str
    # Имя инструмента из спецификации; для выдуманного моделью — имя, как она его написала.
    tool: str
    content: str
    result_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class Round:
    """One model message with tool calls, and the answers to them."""

    at: datetime
    text: str
    calls: tuple[ToolCall, ...]
    answers: tuple[CallAnswer, ...]


@dataclass(frozen=True, slots=True)
class Step:
    """A call as the person saw it: its activity, its detail, how it ended and how long."""

    seq: int
    activity: str
    detail: str | None
    status: str
    duration_ms: int
    code: str | None = None

    @property
    def id(self) -> str:
        """The step's id in the run's stream."""
        return f"step-{self.seq}"

    def stored(self) -> dict[str, JsonValue]:
        """The step as the answer's row keeps it and the history lists it."""
        return {
            "id": self.id, "activity": self.activity, "detail": self.detail,
            "status": self.status, "duration_ms": self.duration_ms, "code": self.code,
        }  # fmt: skip


def summed(usages: list[Usage | None]) -> Usage | None:
    """The usage of several calls; None when none reported any."""
    present = [usage for usage in usages if usage is not None]
    if not present:
        return None
    costs = [usage.reported_cost_usd for usage in present if usage.reported_cost_usd is not None]
    return Usage(
        input_tokens=sum(usage.input_tokens for usage in present),
        cached_tokens=sum(usage.cached_tokens for usage in present),
        output_tokens=sum(usage.output_tokens for usage in present),
        reported_cost_usd=sum(costs, Decimal(0)) if costs else None,
    )


@dataclass(frozen=True, slots=True)
class EarlierWork:
    """A paused run's past, read back for its epilogue: the messages the model reads again,
    the answer so far with its steps and sources, the counts, toolsets and taint it reached."""

    messages: tuple[ChatMessage, ...] = ()
    text: str = ""
    cards: tuple[UUID, ...] = ()
    artifacts: tuple[dict[str, JsonValue], ...] = ()
    steps: tuple[Step, ...] = ()
    sources: tuple[SourceRef, ...] = ()
    rounds: int = 0
    calls: int = 0
    routing: dict[str, JsonValue] = field(default_factory=dict)
    determinism: dict[str, JsonValue] = field(default_factory=dict)
    tool_sequence: tuple[str, ...] = ()
    taint: Taint = Taint.NONE
    taint_sources: tuple[str, ...] = ()
    refused_calls: frozenset[str] = frozenset()
    progress: dict[str, JsonValue] | None = None


@dataclass
class RunWork:
    """The run's rounds and steps so far, its offer of tools and its taint."""

    token: str = field(default_factory=lambda: boundary(secrets.token_bytes(BOUNDARY_BYTES)))
    offer: TurnOffer | None = None
    taint: Taint = Taint.NONE
    taint_sources: list[str] = field(default_factory=list)
    # Предложенная запись: ход встаёт на паузу до решения человека.
    proposed: UUID | None = None
    # Заданный человеку уточняющий вопрос: ход встаёт на паузу до его ответа.
    clarification: UUID | None = None
    # Карточки прогона, прежние вместе: ответ показывает их в истории.
    cards: list[UUID] = field(default_factory=list)
    # Правки, которые Leo внёс сам (ADR 0098 LO-D1): в ответе они среди карточек, уже решённые.
    done: list[UUID] = field(default_factory=list)
    # Артефакты, которые отдали инструменты (AG-R1): ссылки, не содержимое.
    artifacts: list[dict[str, JsonValue]] = field(default_factory=list)
    answers: list[ModelAnswer] = field(default_factory=list)
    rounds: list[Round] = field(default_factory=list)
    steps: list[Step] = field(default_factory=list)
    sources: SourceLedger = field(default_factory=SourceLedger)
    # Раунды и вызовы прогона до этой фазы: возобновлённый прогон продолжает их счёт.
    rounds_before: int = 0
    calls_before: int = 0
    # Вызовы и раунды с инструментами этой фазы: счёт переживает смену сегмента.
    calls_count: int = 0
    tool_rounds: int = 0
    # Момент последней строки раунда в базе: следующие строки идут строго после неё.
    last_row_at: datetime | None = None
    # Controlled Determinism: условия хода и последовательность выбранных инструментов.
    determinism: dict[str, JsonValue] = field(default_factory=dict)
    tool_sequence: list[str] = field(default_factory=list)
    # Ссылки результатов, сохранённых при сжатии: ход не хранит их повторно.
    result_refs: dict[str, str] = field(default_factory=dict)
    spaces: dict[UUID, str] | None = None
    spaces_read: asyncio.Lock = field(default_factory=asyncio.Lock)
    # Отпечатки уже вызванных инструментов с точными аргументами: один ход не повторяет их.
    seen_calls: set[str] = field(default_factory=set)
    # Отпечатки успешных чтений и их набор: после записи в набор чтение можно повторить.
    read_calls: dict[str, str] = field(default_factory=dict)
    # Последний вызов каждого успешного чтения: сжатие контекста освобождает его результат.
    read_call_ids: dict[str, str] = field(default_factory=dict)
    calls_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    # Судья подсказок в тексте (decisions' `content.injection`); None — не привязан.
    watch: InjectionWatch | None = None
    # Сохраняемый план задачи и счётчики реального прогресса хода.
    progress: ProgressState = field(default_factory=ProgressState)
    opened: int = field(default=0, init=False)

    def read_wrapped(self, label: Label, text: str = "", tool: str = CONTEXT_TOOL) -> None:
        """Wrapped text entered the context: the run's taint rises, the label is noted, and
        the text is put to the injection judge unless the run is already suspicious."""
        self.taint = taint_after(self.taint, label)
        if label.text not in self.taint_sources:
            self.taint_sources.append(label.text)
        if self.watch is not None and text and self.taint < Taint.SUSPICIOUS:
            self.watch.start(label, text, tool)

    async def settle_judgements(self) -> None:
        """The pending judgements, within their wait: a positive one makes the run suspicious."""
        if self.watch is not None and await self.watch.settle():
            self.taint = taint_after(self.taint, None, instructions_seen=True)

    def resume_from(self, earlier: EarlierWork, offer: TurnOffer | None = None) -> None:
        """Go on from the run's work before its card: a refusal did not run, and a successful
        read may see fresh data after the decision."""
        self.rounds_before, self.calls_before = earlier.rounds, earlier.calls
        self.determinism = dict(earlier.determinism)
        self.tool_sequence = list(earlier.tool_sequence)
        self.steps = list(earlier.steps)
        self.opened = max((step.seq for step in earlier.steps), default=0)
        self.sources = SourceLedger(earlier.sources)
        self.cards = list(earlier.cards)
        self.artifacts = list(earlier.artifacts)
        self.taint = max(self.taint, earlier.taint)
        self.calls_count = 0
        for label in earlier.taint_sources:
            if label not in self.taint_sources:
                self.taint_sources.append(label)
        answered = {
            message.tool_call_id
            for message in earlier.messages
            if message.role is Role.TOOL and message.tool_call_id is not None
        }
        for message in earlier.messages:
            if message.role is not Role.ASSISTANT:
                continue
            for call in message.tool_calls:
                if call.call_id not in answered or call.call_id in earlier.refused_calls:
                    continue
                offered = offer.tool(call.name) if offer is not None else None
                if offered is not None and offered.spec.effect is ToolEffect.READ:
                    continue
                self.seen_calls.add(call_fingerprint(call.name, call.arguments))

    async def reserve_call(
        self, call_id: str, fingerprint: str, *, read_toolset: str | None = None
    ) -> bool:
        """Claim a call's exact fingerprint for this run; False when it already ran."""
        async with self.calls_lock:
            if fingerprint in self.seen_calls:
                return False
            self.seen_calls.add(fingerprint)
            if read_toolset is not None:
                self.read_calls[fingerprint] = read_toolset
                self.read_call_ids[call_id] = fingerprint
            return True

    async def release_call(self, fingerprint: str) -> None:
        """Allow a call again when its attempt produced no effect (a failed read)."""
        async with self.calls_lock:
            self.seen_calls.discard(fingerprint)
            self.read_calls.pop(fingerprint, None)
            self.read_call_ids = {
                call_id: read for call_id, read in self.read_call_ids.items() if read != fingerprint
            }

    async def release_call_ids(self, call_ids: set[str]) -> None:
        """Allow reads whose results left the model's context to run again."""
        if not call_ids:
            return
        async with self.calls_lock:
            for call_id in call_ids:
                fingerprint = self.read_call_ids.pop(call_id, None)
                if fingerprint is not None:
                    self.seen_calls.discard(fingerprint)
                    self.read_calls.pop(fingerprint, None)

    async def release_reads(self, domains: tuple[str, ...]) -> None:
        """Allow reads of the toolsets a made change invalidated, so the model sees fresh data."""
        if not domains:
            return
        async with self.calls_lock:
            stale = {
                fingerprint
                for fingerprint, toolset in self.read_calls.items()
                if toolset in domains
            }
            for fingerprint in stale:
                self.seen_calls.discard(fingerprint)
                del self.read_calls[fingerprint]
            self.read_call_ids = {
                call_id: read for call_id, read in self.read_call_ids.items() if read not in stale
            }

    def note_tool(self, name: str) -> None:
        """This run selected the tool, in the order the model called it."""
        self.tool_sequence.append(name)

    @property
    def round_number(self) -> int:
        """How many rounds the model has had in the run, those before its card included."""
        return self.rounds_before + len(self.answers)

    def open_step(self) -> int:
        """The next step's number."""
        self.opened += 1
        return self.opened

    @property
    def tool_calls(self) -> int:
        """How many tools the model called in this phase."""
        return self.calls_count

    def total(self, text: str) -> ModelAnswer | None:
        """The model's whole answer: all its text, the last call's end, every call's usage."""
        if not self.answers:
            return None
        last = self.answers[-1]
        return ModelAnswer(
            text=text,
            finish_reason=last.finish_reason,
            usage=summed([answer.usage for answer in self.answers]),
            first_token_ms=next(
                (a.first_token_ms for a in self.answers if a.first_token_ms is not None), None
            ),
            model=last.model,
        )

    def ordered_steps(self) -> list[dict[str, JsonValue]]:
        """The steps in the order they opened."""
        return [step.stored() for step in sorted(self.steps, key=lambda step: step.seq)]
