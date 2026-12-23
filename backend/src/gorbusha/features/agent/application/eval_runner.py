"""A scenario through Leo's real turn, for a person who exists only for the run (AG-D8).

The runner admits the question as the API does and drives the run as an agent worker does —
the same starter, engine, context builder, routing, rounds, wrapper and sources — with only
the model and the world around the person swapped: the scripted double or a real model behind a
recorder, the scenario's answers behind the slices' tools. What the run streamed, what the
tools received and what the model read are gathered into `Observed`; the person's rows and
keys are then erased through the slices' erasure handlers. Runs of different people may go at
once: each person's turn is driven by its own engine.
"""

import asyncio
from collections.abc import AsyncIterator, Callable, Mapping, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime
from functools import partial
from typing import Any
from uuid import UUID

from opentelemetry.trace import NoOpTracer
from prometheus_client import CollectorRegistry
from redis.asyncio import Redis
from sqlalchemy import select

from gorbusha.core.account_data.handlers import AccountDataHandler, AccountRef
from gorbusha.core.agent_tools.bindings import AgentTool
from gorbusha.core.agent_tools.catalog import AgentToolCatalog
from gorbusha.core.agent_tools.spec import ToolSpec
from gorbusha.core.ai.calls import ModelRoute
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.documents.extraction import DocumentReader
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.idempotency.ledger import EffectLedger
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kv.rate_limits import RateLimiter
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.storage.port import ObjectStorage
from gorbusha.core.tasks.declaration import TaskDeclaration
from gorbusha.features.agent.application.action_cards import ActionCards
from gorbusha.features.agent.application.action_proposal import ActionProposer
from gorbusha.features.agent.application.clarifications import Clarifications
from gorbusha.features.agent.application.eval_model import RecordingModel, tools_text
from gorbusha.features.agent.application.eval_observe import observed_turn
from gorbusha.features.agent.application.eval_stage import EvalStage, EvalTools, scenario_problems
from gorbusha.features.agent.application.eval_studio import StudioWords
from gorbusha.features.agent.application.eval_world import world_bindings
from gorbusha.features.agent.application.fleet_presence import present_in_fleet
from gorbusha.features.agent.application.model_stream import DEFAULT_PACE, Pace
from gorbusha.features.agent.application.plain_messages import text_of
from gorbusha.features.agent.application.result_pages import ResultPages
from gorbusha.features.agent.application.run_attachments import AttachmentReader
from gorbusha.features.agent.application.run_context import ContextBuilder
from gorbusha.features.agent.application.run_engine import RunEngine
from gorbusha.features.agent.application.run_engine_parts import EngineParts, ModelStreams
from gorbusha.features.agent.application.run_progress import RunProgressStore
from gorbusha.features.agent.application.run_registry import RunRegistry
from gorbusha.features.agent.application.run_sources import RunSources
from gorbusha.features.agent.application.run_telemetry import RunTelemetry, TurnTimes
from gorbusha.features.agent.application.surface_digest import Subject, SubjectKind
from gorbusha.features.agent.application.threads import Threads
from gorbusha.features.agent.application.tool_offer import TurnRouting
from gorbusha.features.agent.application.tool_parts import ToolParts
from gorbusha.features.agent.application.tool_registry import ToolRegistry
from gorbusha.features.agent.application.turn_commit import TurnParts
from gorbusha.features.agent.application.turn_request import Page, TurnRequest
from gorbusha.features.agent.application.turn_start import TurnStarter
from gorbusha.features.agent.application.turn_task import TurnPayload
from gorbusha.features.agent.domain.budgets import Segment
from gorbusha.features.agent.domain.determinism import TEMPERATURE
from gorbusha.features.agent.domain.endings import Ending
from gorbusha.features.agent.domain.eval_cases import EvalScenario
from gorbusha.features.agent.domain.eval_checks import Observed
from gorbusha.features.agent.domain.threads import MessageRole, ThreadScope
from gorbusha.features.agent.infrastructure.fleet import Fleet
from gorbusha.features.agent.infrastructure.run_log import RunLog
from gorbusha.features.agent.infrastructure.run_metrics import RunMetrics
from gorbusha.features.agent.infrastructure.thread_lease import ThreadLeases
from gorbusha.features.agent.infrastructure.thread_records import SPOKEN, AgentMessageRecord
from gorbusha.features.agent.infrastructure.tool_metrics import ToolMetrics
from gorbusha.features.agent.infrastructure.turn_graph import ModelAnswer, turn_graph
from gorbusha.features.agent.infrastructure.turn_saver import TurnSaver
from gorbusha.features.identity.contracts import Principal


class EvalDataError(ValueError):
    """A scenario no longer fits the tools it names."""


@dataclass(frozen=True, slots=True)
class EvalServices:
    """What the evaluation runs on: the database, the bucket, Valkey, effect keys, the outbox,
    the slices' tools and Leo's own, the erasure handlers that take the made-up people away
    again, and the run's Studio words."""

    transactions: Transactions
    objects: ObjectStorage
    valkey: Redis
    effects: EffectLedger
    limiter: RateLimiter
    outbox: EventOutbox
    erasers: tuple[AccountDataHandler, ...]
    specs: tuple[ToolSpec[Any, Any], ...]
    # Собственные инструменты Leo, как их собирает воркер: канал агента выше этого слоя.
    core_tools: Callable[[ResultPages], tuple[AgentTool, ...]]
    pace: Pace = DEFAULT_PACE
    studio: StudioWords = field(default_factory=StudioWords)
    # Вызовов инструментов разом: ниже пула соединений процесса, как у воркера.
    tool_calls_at_once: int = 4
    # Закреплённые эндпоинты OpenRouter по моделям (AI_MODEL_PROVIDERS), как у воркера.
    model_providers: Mapping[str, tuple[str, ...]] = field(default_factory=dict)


class EvalTelemetry(RunTelemetry):
    """The run's telemetry, keeping each run's context segments as the engine measured them."""

    def __init__(self) -> None:
        super().__init__(RunMetrics(CollectorRegistry()), NoOpTracer())
        self.sizes: dict[UUID, dict[Segment, int]] = {}

    def ended(
        self,
        payload: TurnPayload,
        result: tuple[Ending, ModelAnswer | None],
        times: TurnTimes,
        now: datetime,
    ) -> None:
        """Note the segments, then record as a worker does."""
        self.sizes[payload.run_id] = dict(times.sizes)
        super().ended(payload, result, times, now)


class PersonEngines:
    """The `agent` queue of the evaluation: each person's turn runs at once on its engine."""

    def __init__(self) -> None:
        self.engines: dict[UUID, RunEngine] = {}

    async def send(self, task: TaskDeclaration[TurnPayload], payload: TurnPayload) -> str:
        """Drive the run to its end before answering."""
        del task
        engine = self.engines.get(payload.user_id) if payload.user_id is not None else None
        if engine is None:
            message = "ход оценки без движка своего человека"
            raise LookupError(message)
        await engine.run(payload)
        return str(payload.run_id)


class EvalRunner:
    """Runs scenarios through Leo's turn."""

    def __init__(
        self, services: EvalServices, route: ModelRoute, temperature: float | None = TEMPERATURE
    ) -> None:
        self._services = services
        self._stage = EvalStage()
        ports = PortDirectory()
        ports.install(world_bindings(self._stage, services.studio))
        transactions, valkey = services.transactions, services.valkey
        pages = ResultPages(transactions, ports)
        catalog = AgentToolCatalog()
        catalog.install([*services.core_tools(pages), *EvalTools(self._stage).bind(services.specs)])
        self._tools = {
            tool.spec.name: tool for name in catalog.toolsets() for tool in catalog.toolset(name)
        }
        self._run_log, leases, self._fleet = RunLog(valkey), ThreadLeases(valkey), Fleet(valkey)
        frames = TurnSaver(valkey)
        self._registry = RunRegistry(leases, self._fleet)
        self._telemetry = EvalTelemetry()
        tools = ToolParts(
            pages, RunSources(transactions, ports), asyncio.Semaphore(services.tool_calls_at_once),
            ToolMetrics(CollectorRegistry()), NoOpTracer(),
            ActionProposer(transactions, ActionCards(catalog, ports)),
            Clarifications(transactions),
        )  # fmt: skip
        # Модель у каждого хода своя, за записью; остальное движку оценки общее.
        self._parts_with = partial(
            EngineParts, transactions=transactions, route=route, run_log=self._run_log,
            leases=leases, fleet=self._fleet, registry=self._registry, outbox=services.outbox,
            graph=turn_graph(frames), frames=frames, context=ContextBuilder(ports),
            routing=TurnRouting(ToolRegistry(catalog), ports), tools=tools,
            telemetry=self._telemetry, progress=RunProgressStore(transactions),
            pace=services.pace,
            model_providers=services.model_providers,
            # В мире оценки вложений нет: хранилище не читается ни одним ходом.
            attachments=AttachmentReader(transactions, (services.objects, DocumentReader(), pages)),
        )  # fmt: skip
        self._queue = PersonEngines()
        self._threads = Threads(transactions, (ports, services.effects))
        self._starter = TurnStarter(
            TurnParts(
                transactions, ports, services.effects, services.limiter, self._queue,
                self._run_log, leases, self._fleet, self._threads, frames,
                legacy_temperature=temperature,
            )
        )  # fmt: skip

    @asynccontextmanager
    async def serving(self) -> AsyncIterator[EvalRunner]:
        """The runner as a live agent worker of the fleet, for as long as it runs scenarios."""
        try:
            async with present_in_fleet(self._fleet):
                yield self
        finally:
            await self._registry.close()

    def problems(self, scenarios: Sequence[EvalScenario]) -> list[str]:
        """What in the scenarios no longer fits the tools."""
        return [problem for each in scenarios for problem in scenario_problems(each, self._tools)]

    async def run(
        self,
        scenario: EvalScenario,
        language: str,
        models: Callable[[], ModelStreams],
        *,
        turns: int = 1,
    ) -> tuple[Observed, ...]:
        """The scenario's question asked `turns` times in one thread, each turn as observed;
        `models` gives each turn its model."""
        problems = scenario_problems(scenario, self._tools)
        if problems:
            raise EvalDataError("; ".join(problems))
        principal = Principal(new_id(), token_version=0)
        self._stage.enter(principal.user_id, scenario, language)
        try:
            thread = await self._threads.create(principal, ThreadScope.personal(), new_id().hex)
            return tuple([await self._turn(principal, thread.id, models()) for _ in range(turns)])
        finally:
            self._stage.leave(principal.user_id)
            self._queue.engines.pop(principal.user_id, None)
            for eraser in self._services.erasers:
                await eraser.erase(AccountRef(principal.user_id))

    async def _turn(self, principal: Principal, thread_id: UUID, model: ModelStreams) -> Observed:
        staged = self._stage.of(principal.user_id)
        if staged is None:
            message = "ход оценки без сценария"
            raise LookupError(message)
        recording = RecordingModel(model)
        self._queue.engines[principal.user_id] = RunEngine(self._parts_with(ai=recording))
        scenario, language = staged.scenario, staged.language
        subject = scenario.subject
        page = Page(
            scenario.page,
            Subject(SubjectKind(subject.kind), subject.id) if subject is not None else None,
        )
        request = TurnRequest(scenario.question(language), language, supersede=False, page=page)
        before, proposed = len(staged.runs), len(staged.proposed)
        run_id = await self._starter.start(principal, thread_id, request, new_id().hex)
        events = await self._run_log.after(run_id, 0)
        saved = await self._saved_answer(principal, run_id)
        first = recording.requests[0] if recording.requests else None
        return observed_turn(
            events,
            recording,
            (tuple(staged.runs[before:]), tuple(staged.proposed[proposed:])),
            (
                self._telemetry.sizes.pop(run_id, {}),
                text_of(first.messages[0]) if first is not None else "",
                tools_text(first) if first is not None else "",
            ),
            saved=saved,
        )

    async def _saved_answer(self, principal: Principal, run_id: UUID) -> str:
        """The answer kept in the thread, as the history shows it."""
        async with self._services.transactions.begin(principal.scope(), read_only=True) as session:
            saved = await session.scalar(
                select(AgentMessageRecord.text)
                .where(
                    AgentMessageRecord.run_id == run_id,
                    AgentMessageRecord.role == MessageRole.ASSISTANT.value,
                    SPOKEN,
                )
                .order_by(AgentMessageRecord.created_at.desc(), AgentMessageRecord.id.desc())
                .limit(1)
            )
        return saved or ""
