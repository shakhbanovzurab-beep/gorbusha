"""One evaluated turn as it was seen from outside, with a clock on everything it waited for."""

import time
from collections.abc import AsyncIterator, Callable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Final
from uuid import UUID

from gorbusha.core.ai.calls import CallContext, ModelRoute
from gorbusha.core.ai.requests import ChatRequest, Role, TextPart, ToolCall
from gorbusha.core.ai.results import ChatDelta, Usage
from gorbusha.features.agent.application.eval_model import dotted, input_tokens
from gorbusha.features.agent.application.run_engine_parts import ModelStreams
from gorbusha.features.agent.domain.stream import EventKind, StreamEvent

TURN_EFFECT: Final = "agent.turn"
type StreamModel = Callable[[ModelStreams], ModelStreams]


@dataclass
class Call:
    """One model call: when it began, spoke first and ended, and what it asked for and cost."""

    started: float
    first: float | None = None
    ended: float | None = None
    calls: tuple[ToolCall, ...] = ()
    usage: Usage | None = None
    upstream: str | None = None
    estimated_input: int = 0
    offered: tuple[str, ...] = ()
    failed: str | None = None

    @property
    def tools(self) -> tuple[str, ...]:
        return tuple(dotted(call.name) for call in self.calls)

    @property
    def cost(self) -> Decimal:
        return (self.usage.reported_cost_usd if self.usage else None) or Decimal(0)


@dataclass
class Trace:
    """What one run left: its events with their times, its model calls, what it read."""

    run_id: UUID
    asked: float
    events: list[tuple[float, StreamEvent]] = field(default_factory=list)
    calls: list[Call] = field(default_factory=list)
    request: ChatRequest | None = None

    def kinds(self, kind: EventKind) -> list[tuple[float, StreamEvent]]:
        return [entry for entry in self.events if entry[1].kind is kind]

    @property
    def answer(self) -> str:
        """The text the person was left with: deltas, and the replacement of a withdrawn one."""
        text = ""
        for _, event in self.events:
            if event.kind is EventKind.TEXT_DELTA:
                text += str(event.data.get("text", ""))
            elif event.kind is EventKind.TEXT_REPLACE:
                text = str(event.data.get("text", ""))
        return text.strip()

    @property
    def tools(self) -> tuple[str, ...]:
        return tuple(name for call in self.calls for name in call.tools)

    @property
    def outcome(self) -> str:
        """`answered`, `stopped`, `paused`, a failure's code, or `silent`."""
        for _, event in reversed(self.events):
            if event.kind is EventKind.RUN_COMPLETED:
                return str(event.data.get("outcome"))
            if event.kind is EventKind.RUN_FAILED:
                return str(event.data.get("reason") or event.data.get("code") or "failed")
            if event.kind is EventKind.RUN_PAUSED:
                return "paused"
        return "silent"

    @property
    def cost(self) -> Decimal:
        return sum((call.cost for call in self.calls), Decimal(0))

    def read(self) -> str:
        """Everything the tools of the conversation gave the model."""
        messages = self.request.messages if self.request else ()
        return "\n".join(
            part.text
            for message in messages
            if message.role is Role.TOOL
            for part in message.parts
            if isinstance(part, TextPart)
        )

    def seconds(self, moment: float | None) -> float | None:
        """A moment as seconds since the question."""
        return None if moment is None else round(moment - self.asked, 3)

    def waterfall(self) -> dict[str, Any]:
        """Where the turn's time went."""
        first_event = self.events[0][0] if self.events else None
        first_text = next(iter(self.kinds(EventKind.TEXT_DELTA)), (None, None))[0]
        model = sum((c.ended or c.started) - c.started for c in self.calls)
        between = [
            round(after.started - (before.ended or before.started), 3)
            for before, after in zip(self.calls, self.calls[1:], strict=False)
        ]
        total = self.events[-1][0] - self.asked if self.events else 0.0
        cached = sum(c.usage.cached_tokens for c in self.calls if c.usage)
        read = sum(c.usage.input_tokens for c in self.calls if c.usage)
        return {
            "first_event": self.seconds(first_event),
            "context": self.seconds(self.calls[0].started) if self.calls else None,
            "first_text": self.seconds(first_text),
            "total": round(total, 3),
            "model": round(model, 3),
            "model_first": [
                round(c.first - c.started, 3) for c in self.calls if c.first is not None
            ],
            "model_whole": [round((c.ended or c.started) - c.started, 3) for c in self.calls],
            "between_rounds": between,
            "overhead": round(total - model, 3),
            "input_tokens": read,
            "cached_tokens": cached,
        }


class RecordedModel:
    """The process's AI port with each streamed call noted on its run's trace."""

    def __init__(self, inner: ModelStreams, traces: dict[UUID | None, Trace]) -> None:
        self._inner = inner
        self._traces = traces
        # Сценарий может подменить модель на время прогона: сбой, задержка, готовые раунды.
        self.double: StreamModel | None = None

    def __getattr__(self, name: str) -> object:
        found: object = getattr(self._inner, name)
        return found

    async def stream_chat(
        self, context: CallContext, route: ModelRoute, request: ChatRequest
    ) -> AsyncIterator[ChatDelta]:
        """The inner model's answer, passed on piece by piece."""
        trace = self._traces.get(run_of(context.effect_key))
        call = Call(time.monotonic(), estimated_input=input_tokens(request))
        call.offered = tuple(dotted(tool.name) for tool in request.tools)
        if trace is not None:
            trace.calls.append(call)
            trace.request = request
        source = self.double(self._inner) if self.double is not None else self._inner
        try:
            async for delta in source.stream_chat(context, route, request):
                if call.first is None:
                    call.first = time.monotonic()
                call.usage = delta.usage or call.usage
                call.calls = delta.tool_calls or call.calls
                call.upstream = delta.upstream or call.upstream
                yield delta
        except Exception as error:
            call.failed = f"{type(error).__name__}: {error!r}"
            raise
        finally:
            call.ended = time.monotonic()


def run_of(effect_key: str) -> UUID | None:
    """The run a call belongs to, from its effect key (`agent.turn:<run>:<round>`)."""
    parts = effect_key.split(":")
    return UUID(parts[1]) if parts[0] == TURN_EFFECT and len(parts) > 1 else None


def share(part: int, whole: int) -> float:
    """A share as a fraction; zero of nothing."""
    return part / whole if whole else 0.0


def percentile(values: Sequence[float], share_of: float) -> float | None:
    """The nearest-rank percentile of the values."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, round(share_of * len(ordered) + 0.5) - 1))]
