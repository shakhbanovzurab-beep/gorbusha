"""One round of tool calls: checked and run at once within their limits (Leo §8.3).

The model's calls of a round run in parallel, at most eight; the rest are refused, and so is
the last call of an answer the token limit cut. Reads and untainted egress calls run at once
through the bulkhead below the process's database pool. A write, and a call that sends data
out once the run is tainted, goes to `WriteRound`: proposals wait for a card one at a time in
the model's order, while reversible changes Leo may make itself run in parallel where their
targets do not overlap. A call of a tool not offered, or with arguments its schema refuses,
is answered with an error the model can act on and never runs; a failure is the model's to
explain, never the run's end. What the model reads back is `tool_read_back`'s; the person
sees each call as a step, each growth of sources and each artifact by its reference.
"""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import structlog
from opentelemetry.trace import Tracer
from pydantic import BaseModel, JsonValue

from gorbusha.core.agent_tools.arguments import parse_arguments
from gorbusha.core.agent_tools.bindings import ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolError, ToolErrorCode, ToolResult
from gorbusha.core.agent_tools.spec import ToolEffect, ToolSpec
from gorbusha.core.ai.requests import ChatMessage, ToolCall
from gorbusha.features.agent.application.action_proposal import ActionProposer
from gorbusha.features.agent.application.clarifications import Clarifications
from gorbusha.features.agent.application.result_pages import ResultPages
from gorbusha.features.agent.application.run_sources import RunSources, listed
from gorbusha.features.agent.application.run_work import CallAnswer, Round, RunWork, Step
from gorbusha.features.agent.application.tool_answers import (
    duplicate_content,
    error_content,
    step_detail,
    tool_failed_repeatedly,
    tool_repeated_too_often,
)
from gorbusha.features.agent.application.tool_artifacts import artifact_of
from gorbusha.features.agent.application.tool_clarification import (
    ask_index_of,
    clarification_round,
)
from gorbusha.features.agent.application.tool_follow import follow
from gorbusha.features.agent.application.tool_offer import TurnOffer
from gorbusha.features.agent.application.tool_read_back import ResultReader
from gorbusha.features.agent.application.tool_registry import OfferedTool
from gorbusha.features.agent.application.tool_round_helpers import (
    RoundOrder,
    card_indices_of,
    dispatch,
    named_calls,
    note_chosen,
    refusals_of,
    round_messages,
)
from gorbusha.features.agent.application.turn_task import Emitter, TurnPayload
from gorbusha.features.agent.application.write_round import WriteRound
from gorbusha.features.agent.domain.budgets import FAILED_CALLS_PER_TOOL, estimate_tokens
from gorbusha.features.agent.domain.call_keys import call_fingerprint
from gorbusha.features.agent.domain.core_tools import LOAD_TOOLSET
from gorbusha.features.agent.domain.runs import TURN_DEADLINE
from gorbusha.features.agent.domain.stream import EventKind
from gorbusha.features.agent.domain.threads import StepStatus
from gorbusha.features.agent.infrastructure.tool_metrics import ToolMetrics
from gorbusha.features.agent.infrastructure.turn_graph import LENGTH_FINISH, ModelAnswer

log = structlog.stdlib.get_logger(__name__)
OK = "ok"


@dataclass(frozen=True, slots=True)
class ToolParts:
    """What a round works with: kept results, the run's sources, the bulkhead, numbers and
    spans, and the proposer of writes."""

    pages: ResultPages
    sources: RunSources
    bulkhead: asyncio.Semaphore
    metrics: ToolMetrics
    tracer: Tracer
    proposer: ActionProposer
    clarifications: Clarifications


class ToolRound:
    """Runs the calls of one model answer for one run."""

    def __init__(
        self,
        parts: ToolParts,
        run: tuple[TurnPayload, RunWork, Emitter],
        clock: Callable[[], float] = time.monotonic,
        wall_clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._parts = parts
        self._payload, self._work, self._emitter = run
        self._clock = clock
        self._wall_clock = wall_clock
        self._reader = ResultReader(
            (parts.pages, parts.sources, parts.bulkhead), (self._payload, self._work)
        )

    def _context(self) -> ToolContext:
        """The per-call context: every call gets its own 180 s budget from its start."""
        return ToolContext(
            self._payload.scope(), self._payload.run_id,
            self._wall_clock() + TURN_DEADLINE, self._work.taint,
        )  # fmt: skip

    async def run(
        self, number: int, answer: ModelAnswer, *, replay: bool = False
    ) -> tuple[ChatMessage, ...]:
        """The model's message and an answer to each of its calls, in their order."""
        offer = self._offer()
        calls = named_calls(answer, number)
        context = self._context()
        card = card_indices_of(offer, calls, context)
        refusals = refusals_of(offer, calls, cut=answer.finish_reason == LENGTH_FINISH)
        writes = WriteRound(
            self._parts, (self._payload, self._work, self._emitter), self._clock, self._wall_clock
        )

        async def answer_call(index: int) -> CallAnswer:
            return await self._answer(
                offer, calls[index], self._context(), refused=refusals.get(index)
            )

        ask_index = ask_index_of(offer, calls, refusals)
        if ask_index is not None:
            final = await clarification_round(
                (self._parts.clarifications, self._payload, self._work, self._emitter),
                offer, calls, refusals, ask_index,
            )  # fmt: skip
        else:
            order = RoundOrder(number, offer, calls, card, refusals, context, replay)
            final = await dispatch(answer_call, writes, order)
        note_chosen(self._work, offer, calls, number)
        self._work.rounds.append(Round(datetime.now(UTC), answer.text, calls, final))
        self._work.calls_count += len(calls)
        self._work.tool_rounds += 1
        return round_messages(answer.text, calls, final)

    def _offer(self) -> TurnOffer:
        if self._work.offer is None:
            message = "раунд инструментов до выбора наборов"
            raise RuntimeError(message)
        return self._work.offer

    async def _answer(
        self, offer: TurnOffer, call: ToolCall, context: ToolContext, *, refused: str | None
    ) -> CallAnswer:
        offered = offer.tool(call.name)
        if refused is not None or offered is None:
            return CallAnswer(call.call_id, call.name, refused or "")
        spec = offered.spec
        arguments = parse_arguments(spec, call.arguments)
        if isinstance(arguments, ToolError):
            return CallAnswer(call.call_id, spec.name, error_content(arguments))
        return await self._read(offer, offered, call, arguments, context)

    async def _read(
        self,
        offer: TurnOffer,
        offered: OfferedTool,
        call: ToolCall,
        arguments: BaseModel,
        context: ToolContext,
    ) -> CallAnswer:
        spec = offered.spec
        if spec.name == LOAD_TOOLSET and not offer.may_load(str(getattr(arguments, "name", ""))):
            invalid = ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "name"})
            return CallAnswer(call.call_id, spec.name, error_content(invalid))
        fingerprint = call_fingerprint(spec.name, arguments.model_dump(mode="json"))
        if self._work.failure_streak(spec.name) >= FAILED_CALLS_PER_TOOL:
            log.info("Leo: инструмент уже падал подряд, повтор отклонён", tool=spec.name)
            return CallAnswer(call.call_id, spec.name, tool_failed_repeatedly())
        read_toolset = spec.toolset if spec.effect is ToolEffect.READ else None
        refusal, guarded = await self._claim_read(spec, fingerprint, read_toolset)
        if refusal is not None:
            return CallAnswer(call.call_id, spec.name, refusal)
        seq = self._work.open_step()
        opened: dict[str, JsonValue] = {"id": f"step-{seq}", "seq": seq, "activity": spec.name}
        detail = step_detail(spec, arguments)
        await self._emitter.emit(EventKind.STEP_STARTED, opened | {"detail": detail})
        began = self._clock()
        attributes = {"tool.effect": spec.effect.value}
        name = f"tool.{spec.name}"
        with self._parts.tracer.start_as_current_span(name, attributes=attributes) as span:
            result = await self._execute(offered, arguments, context)
            offer.called(offered)
            read = await self._reader.read(offer, offered, result, context)
            outcome = OK if result.error is None else result.error.code.value
            if guarded and await self._work.reads.end(spec.name, succeeded=outcome == OK):
                log.info("Leo: инструмент вызывается слишком часто", tool=spec.name)
            span.set_attribute("tool.outcome", outcome)
            span.set_attribute("tool.result_tokens", estimate_tokens(read.text))
        seconds = self._clock() - began
        self._parts.metrics.called(spec.toolset, spec.effect.value, outcome, seconds)
        status = StepStatus.DONE if result.error is None else StepStatus.FAILED
        step = Step(seq, spec.name, detail, status.value, int(seconds * 1000),
                    None if result.error is None else outcome)  # fmt: skip
        self._work.steps.append(step)
        closed = opened | {"duration_ms": step.duration_ms}
        if result.error is None:
            await self._emitter.emit(EventKind.STEP_COMPLETED, closed)
            await follow(self._parts.metrics, self._emitter, offer, spec.name, result.output)
            for artifact in result.artifacts:
                handed = artifact_of(artifact)
                self._work.artifacts.append(handed)
                await self._emitter.emit(EventKind.ARTIFACT, handed)
        else:
            await self._emitter.emit(EventKind.STEP_FAILED, closed | {"code": outcome})
            await self._work.release_call(fingerprint)
        if read.new_sources:
            sources = listed(self._work, self._payload.language)
            await self._emitter.emit(EventKind.SOURCES, {"sources": list(sources)})
        return CallAnswer(call.call_id, spec.name, read.text, read.result_id)

    async def _claim_read(
        self,
        spec: ToolSpec[Any, Any],
        fingerprint: str,
        read_toolset: str | None,
    ) -> tuple[str | None, bool]:
        """Claim one read call and its repeat slot; a refusal text and guarded flag."""
        if not await self._work.reserve_call(fingerprint, read_toolset=read_toolset):
            log.info("Leo: повторный вызов инструмента отклонён", tool=spec.name)
            return duplicate_content(), False
        guarded = read_toolset is not None and spec.toolset != "core"
        if guarded and await self._work.reads.begin(spec.name) is None:
            await self._work.release_call(fingerprint)
            log.info("Leo: исчерпан лимит повторов чтения", tool=spec.name)
            return tool_repeated_too_often(), False
        return None, guarded

    async def _execute(
        self, offered: OfferedTool, arguments: BaseModel, context: ToolContext
    ) -> ToolResult[Any]:
        """The tool's result within its timeout; a failure as its typed error."""
        spec, tool = offered.spec, offered.tool
        if not isinstance(tool, ReadTool):
            return ToolResult.failed(ToolErrorCode.FAILED)
        limit = min(spec.timeout.total_seconds(), context.remaining_seconds())
        try:
            async with asyncio.timeout(max(limit, 0.0)), self._parts.bulkhead:
                return await tool.run(arguments, context)
        except TimeoutError:
            return ToolResult.failed(ToolErrorCode.TIMEOUT)
        # Сбой инструмента — ошибка для модели, не конец хода; стек — в журнал.
        except Exception:
            log.exception("Инструмент Leo упал", tool=spec.name)
            return ToolResult.failed(ToolErrorCode.FAILED)
