"""The nodes' work for one run: the context and its tools, each model round, each tool round,
and the conversation again after a card's decision or a segment handoff.

The context and the run's toolsets are read in one transaction as the person; wrapped text in
the context taints the run before the first round. The conversation lives in the database,
never in the frame's state: a continued run rebuilds its request from the context, its saved
round rows and the server note on a decided card, and goes on with its steps, sources, taint
and toolsets as they were. Each round asks the model under its own effect key, with the tools
its number allows; a pending model answer resumes its tools from the checkpoint without
asking the model again. A segment hands the run on before the next model round once its soft
time budget is spent, or when a restored pending round already proposed a card.
"""

import time
from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta
from uuid import UUID

import structlog

from gorbusha.core.agent_tools.provenance import Provenance
from gorbusha.core.ai.calls import CallContext, CallOrigin
from gorbusha.core.ai.requests import ChatMessage, ChatRequest
from gorbusha.features.agent.application.effort_judging import EffortJudging
from gorbusha.features.agent.application.page_toolsets import page_section
from gorbusha.features.agent.application.prepared_context import PreparedContext
from gorbusha.features.agent.application.round_notes import model_tools_and_note
from gorbusha.features.agent.application.run_checkpoint import RecalledState
from gorbusha.features.agent.application.run_continuation import Attempt
from gorbusha.features.agent.application.run_engine_parts import EngineParts
from gorbusha.features.agent.application.run_manifest import record_manifest
from gorbusha.features.agent.application.run_progress_state import STALL_WARN
from gorbusha.features.agent.application.run_steps_types import RunState
from gorbusha.features.agent.application.steps_checkpoint import (
    PauseRestoredError,
    SegmentBoundaryError,
    recalled_of,
    restore_attempt,
    save_checkpoint,
    save_round_checkpoint,
    segment_expired,
)
from gorbusha.features.agent.application.steps_model import ModelCaller, with_images
from gorbusha.features.agent.application.steps_model_fit import answer_with_context
from gorbusha.features.agent.application.steps_resume import (
    ResumedRequest,
    resume_after_action,
    resume_after_clarification,
)
from gorbusha.features.agent.application.thinking import shaped
from gorbusha.features.agent.application.tool_offer import TurnOffer
from gorbusha.features.agent.application.tool_round import ToolRound
from gorbusha.features.agent.application.turn_route import call_class_of
from gorbusha.features.agent.domain.budgets import Segment, estimate_tokens, round_policy
from gorbusha.features.agent.domain.operator import payer_of
from gorbusha.features.agent.domain.pauses import PauseKind, PauseRef
from gorbusha.features.agent.domain.runs import TURN_DEADLINE
from gorbusha.features.agent.domain.stream import EventKind
from gorbusha.features.agent.domain.wrapper import Label, unwrapped
from gorbusha.features.agent.infrastructure.turn_graph import ModelAnswer

log = structlog.stdlib.get_logger(__name__)


class RunSteps:
    """The frame's steps of one run segment."""

    def __init__(
        self,
        parts: EngineParts,
        run: RunState,
        attempt: Attempt,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._parts = parts
        self._run = run
        self._attempt = attempt
        self._monotonic = monotonic
        self._segment_started = monotonic()
        self._request: ChatRequest | None = None
        self._base_count = 0
        self._recalled: RecalledState | None = None
        self._reasoning_off = False
        self._pending_replay: ModelAnswer | None = None
        self._replay_tools = False
        self._answers_at_start = len(run.work.answers)
        self._model = ModelCaller(parts, run, monotonic)
        if attempt.checkpoint.prepared and attempt.checkpoint.pending is not None:
            answers = run.work.answers
            self._pending_replay = answers[-1] if answers else None

    async def context(self) -> None:
        """Read the context or restore a continued segment's request and tools."""
        payload, sizes, run = self._run.payload, self._run.times.sizes, self._run
        if self._attempt.checkpoint.prepared:
            restored_labels: list[tuple[Provenance, str]] = []
            restored = await restore_attempt(
                self._parts, payload, self._attempt.checkpoint, sizes, restored_labels
            )
            self._recalled = restored.recalled
            self._attach(
                restored.request, restored.offer, restored_labels, restored.messages,
                manifest=False,
            )  # fmt: skip
            await self._canonical_text()
            return
        if self._attempt.resumed_clarification_id is not None:
            await self.resume_clarification(self._attempt.resumed_clarification_id)
            await self._canonical_text()
            return
        if self._attempt.resumed_action_id is not None:
            await self.resume(self._attempt.resumed_action_id)
            await self._canonical_text()
            return
        images = await self._parts.attachments.read(payload, run.work, run.emitter)
        labels: list[tuple[Provenance, str]] = []
        routing, effort = self._parts.routing, EffortJudging(self._parts.ports)
        with self._parts.telemetry.context():
            async with self._parts.transactions.begin(payload.scope(), read_only=True) as session:
                offer = await routing.offer(session, payload)
                asked = await routing.ask(session, payload, offer)
                judged = await effort.ask(session, payload, page_section(payload))
                try:
                    prepared = await self._parts.context.prepare(
                        session, payload, sizes, labels, recall=True
                    )
                except BaseException:
                    routing.drop(asked)
                    effort.drop(judged)
                    raise
            await routing.settle(offer, asked)
            raised = await effort.settle(judged)
            request = await self._recalled_request(prepared, sizes, labels)
        if raised is not None:
            request = replace(request, reasoning=raised)
        self._attach(with_images(request, images), offer, labels, (), manifest=True)
        await self._canonical_text()

    async def _canonical_text(self) -> None:
        """On a later segment, replace stale streamed text with the restored answer."""
        if self._attempt.segment > 1:
            await self._run.emitter.emit(EventKind.TEXT_REPLACE, {"text": self._run.buffer.text})

    async def _recalled_request(
        self,
        prepared: PreparedContext,
        sizes: dict[Segment, int],
        labels: list[tuple[Provenance, str]],
    ) -> ChatRequest:
        """The request with what memory recalled for the question, awaited after the
        transaction; nothing in time is nothing."""
        pending = () if prepared.recalling is None else (prepared.recalling,)
        recalled = await self._parts.context.memory.recalled(pending)
        self._run.work.determinism["memory"] = {
            "on": prepared.memory_on,
            "recalled": prepared.recalling is not None,
        }
        labels.extend(recalled.tainting)
        sizes[Segment.VOLATILE] = sizes.get(Segment.VOLATILE, 0) + estimate_tokens(recalled.text)
        self._recalled = recalled_of(recalled)
        return self._parts.context.build(prepared, recalled)

    async def resume(self, action_id: UUID) -> None:
        """After the card's decision: rebuild the request with the action's note."""
        self._resumed(await resume_after_action(self._parts, self._run, action_id))

    async def resume_clarification(self, clarification_id: UUID) -> None:
        """After the person's answer: put it in the ask_user row and continue the task."""
        self._resumed(await resume_after_clarification(self._parts, self._run, clarification_id))

    def _resumed(self, resumed: ResumedRequest) -> None:
        """Go on with a rebuilt request; what memory recalled before the pause is not kept."""
        self._recalled = None
        self._attach(
            resumed.request, resumed.offer, resumed.labels, resumed.messages, manifest=False
        )

    def _attach(
        self,
        request: ChatRequest,
        offer: TurnOffer,
        labels: list[tuple[Provenance, str]],
        earlier: tuple[ChatMessage, ...],
        *,
        manifest: bool,
    ) -> None:
        work, payload = self._run.work, self._run.payload
        work.offer = offer
        limit = payload.route.output_limit if payload.route is not None else None
        request = shaped(request, limit, think_longer=payload.think_longer)
        route = self._run.route
        pins = () if route is None else self._parts.model_providers.get(route.primary.model, ())
        request = replace(request, provider_order=tuple(pins))
        for provenance, text in labels:
            work.read_wrapped(Label.of(provenance), unwrapped(text))
        self._run.times.sizes[Segment.TOOLS] = offer.tokens()
        self._base_count = len(request.messages)
        self._request = replace(request, messages=(*request.messages, *earlier))
        if manifest:
            record_manifest(work, payload, self._run.route, self._request, offer)

    async def model(self) -> ModelAnswer:
        """One round's answer through the provider port, streamed as it is written."""
        work, payload, route = self._run.work, self._run.payload, self._run.route
        if work.proposed is not None:
            raise PauseRestoredError(work.proposed)
        if work.clarification is not None:
            raise PauseRestoredError(work.clarification, clarification=True)
        if self._pending_replay is not None:
            answer, self._pending_replay = self._pending_replay, None
            self._replay_tools = bool(answer.tool_calls)
            return answer
        if len(work.answers) > self._answers_at_start and segment_expired(
            self._segment_started, self._monotonic()
        ):
            raise SegmentBoundaryError
        request = self._current()
        if route is None:
            message = "раунд модели без маршрута"
            raise RuntimeError(message)
        number = work.round_number + 1
        policy = round_policy(number, think_longer=payload.think_longer)
        tools, note = model_tools_and_note(work.offer, policy, work)
        if work.progress.stalled_rounds >= STALL_WARN:
            log.warning(
                "Leo: застой выполнения",
                round=number,
                stalled_rounds=work.progress.stalled_rounds,
                progress_events=work.progress.progress_count,
                explored_reads=len(work.progress.explored_reads),
                completed_by=work.progress.completed_by,
                tools_offered=bool(tools),
            )
        scope, platform = payer_of(payload.scope())
        context = CallContext(
            effect_key=f"agent.turn:{payload.run_id}:{number}",
            feature="agent.turn",
            call_class=call_class_of(payload.route),
            origin=CallOrigin.INTERACTIVE,
            scope=scope,
            platform_account=platform,
            cross_border_consent=payload.cross_border_consent,
            deadline=TURN_DEADLINE,
        )
        answer, self._reasoning_off = await answer_with_context(
            self._parts, self._run, self._model, request, self._base_count, context, route,
            tools=tools, note=note, reasoning_off=self._reasoning_off,
        )  # fmt: skip
        log.info(
            "Leo: раунд модели",
            round=number,
            finish=answer.finish_reason,
            tool_calls=[call.name for call in answer.tool_calls],
            model=answer.model,
            upstream=answer.upstream,
            temperature=request.temperature,
            seed=request.seed,
        )
        work.answers.append(answer)
        self._replay_tools = False
        if answer.tool_calls:
            await save_checkpoint(
                self._parts, self._run, self._attempt.segment,
                recalled=self._recalled, pending=answer,
            )  # fmt: skip
        return answer

    async def tools(self) -> PauseRef | None:
        """Run the last answer's calls into the conversation; the pause they opened."""
        run, request = self._run, self._current()
        began = self._monotonic()
        try:
            round_messages = await ToolRound(
                self._parts.tools, (run.payload, run.work, run.emitter)
            ).run(run.work.round_number, run.work.answers[-1], replay=self._replay_tools)
        finally:
            run.times.tools += timedelta(seconds=self._monotonic() - began)
        self._replay_tools = False
        self._request = replace(request, messages=(*request.messages, *round_messages))
        await save_round_checkpoint(
            self._parts, run, self._attempt.segment, run.work.rounds[-1], recalled=self._recalled
        )
        if run.work.proposed is not None:
            return PauseRef.of(PauseKind.ACTION, run.work.proposed)
        if run.work.clarification is not None:
            return PauseRef.of(PauseKind.CLARIFICATION, run.work.clarification)
        return None

    def answer(self) -> ModelAnswer | None:
        """The model's last answer in this run."""
        answers = self._run.work.answers
        return answers[-1] if answers else None

    def _current(self) -> ChatRequest:
        if self._request is None:
            message = "раунд хода до его контекста"
            raise RuntimeError(message)
        return self._request
