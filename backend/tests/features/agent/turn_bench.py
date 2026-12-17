"""Turns end to end over the slot's database and Valkey (agent step 5a).

The API's routes admit and stream; the `agent` queue is an inline worker that drives a sent
turn at once in the background, unless the bench holds it to play a lost worker; the model is
a script of pieces, with a pause or a gate between them and an optional failure at the end.
The plan's token decision and the person's consent are doubles the test sets.
"""

import asyncio
import json
import uuid
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Final

import httpx
import pytest_asyncio
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from prometheus_client import CollectorRegistry
from redis.asyncio import Redis

from gorbusha.core.agent_tools.catalog import AgentToolCatalog
from gorbusha.core.ai.calls import ModelRef, ModelRoute, Provider
from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.documents.extraction import DocumentReader
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.idempotency.ledger import EffectLedger
from gorbusha.core.idempotency.metrics import EffectKeyMetrics
from gorbusha.core.kv.metrics import KeyValueMetrics
from gorbusha.core.kv.rate_limits import RateLimit, RateLimiter
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.agent.application.action_cards import ActionCards
from gorbusha.features.agent.application.action_proposal import ActionProposer
from gorbusha.features.agent.application.clarifications import Clarifications
from gorbusha.features.agent.application.friction_judging import FrictionJudging
from gorbusha.features.agent.application.history import History
from gorbusha.features.agent.application.model_stream import Pace
from gorbusha.features.agent.application.result_pages import ResultPages
from gorbusha.features.agent.application.run_attachments import AttachmentReader
from gorbusha.features.agent.application.run_context import ContextBuilder
from gorbusha.features.agent.application.run_engine import RunEngine
from gorbusha.features.agent.application.run_engine_parts import EngineParts
from gorbusha.features.agent.application.run_progress import RunProgressStore
from gorbusha.features.agent.application.run_registry import RunRegistry
from gorbusha.features.agent.application.run_sources import RunSources
from gorbusha.features.agent.application.run_streams import RunStreams
from gorbusha.features.agent.application.run_telemetry import RunTelemetry
from gorbusha.features.agent.application.threads import Threads
from gorbusha.features.agent.application.tool_offer import TurnRouting
from gorbusha.features.agent.application.tool_registry import ToolRegistry
from gorbusha.features.agent.application.tool_round import ToolParts
from gorbusha.features.agent.application.turn_commit import TurnParts
from gorbusha.features.agent.application.turn_start import TurnStarter
from gorbusha.features.agent.channels.agent_tools import core_tools
from gorbusha.features.agent.channels.http.callers import operator_mount, person_mount
from gorbusha.features.agent.channels.http.clarifications import build_clarifications_router
from gorbusha.features.agent.channels.http.threads import build_threads_router
from gorbusha.features.agent.channels.http.turns import build_turns_router
from gorbusha.features.agent.contracts import FRICTION_JUDGE, INJECTION_JUDGE, TURN_ROUTER
from gorbusha.features.agent.contracts.effort import TURN_EFFORT_JUDGE
from gorbusha.features.agent.infrastructure.fleet import Fleet
from gorbusha.features.agent.infrastructure.log_tail import LogTail
from gorbusha.features.agent.infrastructure.run_log import RunLog
from gorbusha.features.agent.infrastructure.run_metrics import RunMetrics
from gorbusha.features.agent.infrastructure.thread_lease import ThreadLeases
from gorbusha.features.agent.infrastructure.tool_metrics import ToolMetrics
from gorbusha.features.agent.infrastructure.turn_graph import turn_graph
from gorbusha.features.agent.infrastructure.turn_saver import TurnSaver
from gorbusha.features.agent.module import AGENT
from gorbusha.features.billing.contracts import TOKEN_ALLOWANCE
from gorbusha.features.files.application.upload_rules import UploadRequest
from gorbusha.features.files.contracts import UPLOADS, UploadPurpose
from gorbusha.features.identity.contracts import (
    ACCOUNT_PROFILE_READER,
    ADMIN_GATE,
    AUTHENTICATOR,
    CONSENT_READER,
    Principal,
)
from gorbusha.features.notes.contracts import MEETING_READER
from gorbusha.features.workspaces.contracts import MEMBERSHIP_READER, WORKSPACE_READER
from gorbusha.features.workspaces.infrastructure.membership_reader import (
    MembershipDirectory,
    WorkspaceDirectory,
)
from tests.core.web.probe_app import build_probe_app, client_of
from tests.features.agent.bench_doubles import BenchDoubles, memory_bindings
from tests.features.agent.tool_doubles import ProbeTools
from tests.features.agent.turn_doubles import (
    WAIT,
    AdminSession,
    InlineQueue,
    Meetings,
    Profiles,
    ScriptedModel,
    Terms,
)
from tests.features.billing.people_bench import BearerOfTheTest, bearer
from tests.features.files.upload_bench import UploadBench
from tests.harness.connections import Connection
from tests.harness.database_access import (
    DatabaseAccess,
    ProcessShape,
    open_database_access,
    slot_url,
)
from tests.harness.run_slot import RunSlot

ROUTE: Final = ModelRoute(ModelRef(Provider.OPENROUTER, "probe/leo"))
QUICK: Final = Pace(flush=timedelta(milliseconds=20), stall=timedelta(seconds=2))
# Тесты задают много ходов подряд; предел частоты проверяет свой тест.
GENEROUS: Final = RateLimit("agent.turn_bench", 1_000, timedelta(minutes=1), 1_000)


@dataclass(frozen=True, slots=True)
class TurnBench:
    """The routes, the inline worker, the model and the terms over the slot."""

    http: httpx.AsyncClient
    db: DatabaseAccess
    valkey: Redis
    model: ScriptedModel
    queue: InlineQueue
    terms: Terms
    parts: EngineParts
    run_slot: RunSlot
    meetings: Meetings
    # Реестр метрик стенда и снятые спаны: тесты телеметрии читают их.
    observed: tuple[CollectorRegistry, InMemorySpanExporter]
    tools: ProbeTools
    catalog: AgentToolCatalog
    # Порты стенда: карточки читают через них профиль и пространства.
    ports: PortDirectory
    # Загрузки слота: вложения вопросов идут через них, как у files.
    uploads: UploadBench
    # Приём ходов: тест переключает Controlled Determinism на этом же объекте.
    starter: TurnStarter

    @property
    def connection(self) -> Connection:
        """The slot's connection to the database, as the tables' owner."""
        return self.run_slot.claimed.connection

    @asynccontextmanager
    async def sweeping(self) -> AsyncIterator[Transactions]:
        """Transactions as the workers open them: a sweep's listing may take the sweep role."""
        shape = ProcessShape(role=ProcessRole.WORKERS)
        async with open_database_access(slot_url(self.run_slot), shape) as workers:
            yield workers.transactions

    async def attachment(self, person: uuid.UUID, name: str, body: bytes, kind: str) -> str:
        """A ready `leo_attachment` upload of the person: its id."""
        principal = Principal(person, 0)
        request = UploadRequest(UploadPurpose.LEO_ATTACHMENT, name, kind, len(body))
        view = await self.uploads.service.create(principal, request)
        [link] = view.links
        async with httpx.AsyncClient() as client:
            put = await client.put(
                link.request.url, content=body, headers=dict(link.request.headers)
            )
        assert put.status_code == 200, put.text
        await self.uploads.service.complete(principal, view.id)
        return str(view.id)

    async def thread(self, person: uuid.UUID) -> str:
        """A new thread of the person: its id."""
        answer = await self.http.post(
            "/v1/agent/threads",
            json={"scope": {"kind": "personal"}},
            headers=bearer(person) | {"Idempotency-Key": uuid.uuid4().hex},
        )
        assert answer.status_code == 201, answer.text
        return str(answer.json()["id"])

    async def ask(
        self,
        person: uuid.UUID,
        thread: str,
        text: str = "What is Gorbusha?",
        *,
        key: str | None = None,
        **body: object,
    ) -> httpx.Response:
        """A turn and its whole stream."""
        key = key or uuid.uuid4().hex
        return await self.http.post(
            f"/v1/agent/threads/{thread}/turns",
            json={"text": text, **body},
            headers=bearer(person) | {"Idempotency-Key": key},
            timeout=WAIT,
        )


def stream_of(answer: httpx.Response) -> list[tuple[str, int, Mapping[str, Any]]]:
    """The events of an SSE body: kind, number and data; comments skipped."""
    events = []
    for block in answer.text.split("\n\n"):
        fields = dict(
            line.split(": ", 1) for line in block.splitlines() if line and not line.startswith(":")
        )
        if "event" in fields:
            events.append((fields["event"], int(fields["id"]), json.loads(fields["data"])))
    return events


@pytest_asyncio.fixture
async def turn_bench(
    db: DatabaseAccess,
    valkey: Redis,
    run_slot: RunSlot,
    upload_bench: UploadBench,
    bench_doubles: BenchDoubles,
) -> AsyncIterator[TurnBench]:
    """Turns over the slot's database and Valkey, with one agent worker alive in the fleet."""
    terms, model, queue, meetings = Terms(), ScriptedModel(), InlineQueue(), Meetings()
    ports = PortDirectory()
    ports.install(
        [
            AUTHENTICATOR.bind(BearerOfTheTest()),
            ADMIN_GATE.bind(AdminSession()),
            MEMBERSHIP_READER.bind(MembershipDirectory()),
            TOKEN_ALLOWANCE.bind(terms),
            CONSENT_READER.bind(terms),
            ACCOUNT_PROFILE_READER.bind(Profiles()),
            MEETING_READER.bind(meetings),
            WORKSPACE_READER.bind(WorkspaceDirectory()),
            UPLOADS.bind(upload_bench.claims),
            *(FRICTION_JUDGE.bind(judge) for judge in bench_doubles.judges),
            *(TURN_ROUTER.bind(router) for router in bench_doubles.routers),
            *(TURN_EFFORT_JUDGE.bind(judge) for judge in bench_doubles.efforts),
            *(INJECTION_JUDGE.bind(judge) for judge in bench_doubles.injections),
            *memory_bindings(bench_doubles.memories),
            *bench_doubles.extra,
        ]
    )
    registry = CollectorRegistry()
    effects = EffectLedger(EffectKeyMetrics(registry))
    run_log, leases, fleet = RunLog(valkey), ThreadLeases(valkey), Fleet(valkey)
    tail, runs = LogTail(valkey, run_log), RunRegistry(leases, fleet)
    outbox = EventOutbox(EventTypes([*AGENT.events]))
    metrics, spans = RunMetrics(registry), InMemorySpanExporter()
    tracing = TracerProvider(shutdown_on_exit=False)
    tracing.add_span_processor(SimpleSpanProcessor(spans))
    tracer = tracing.get_tracer("gorbusha.agent")
    telemetry = RunTelemetry(metrics, tracer)
    pages, tools = ResultPages(db.transactions, ports), bench_doubles.tools
    catalog = AgentToolCatalog()
    catalog.install([*core_tools(pages), *tools.bound()])
    sources = RunSources(db.transactions, ports)
    cards = ActionCards(catalog, ports)
    judging = FrictionJudging(ports, cards, db.transactions)
    clarifications = Clarifications(db.transactions, queue)
    tool_parts = ToolParts(
        pages, sources, asyncio.Semaphore(4), ToolMetrics(registry), tracer,
        ActionProposer(db.transactions, cards, judging=judging), clarifications,
    )  # fmt: skip
    frames = TurnSaver(valkey)
    parts = EngineParts(
        db.transactions, model, ROUTE, run_log, leases, fleet, runs, outbox,
        turn_graph(frames), frames, ContextBuilder(ports),
        TurnRouting(ToolRegistry(catalog), ports), tool_parts, telemetry,
        AttachmentReader(db.transactions, (upload_bench.objects, DocumentReader(), pages)),
        RunProgressStore(db.transactions), QUICK, ports,
    )  # fmt: skip
    queue.engine = RunEngine(parts, queue)
    threads = Threads(db.transactions, (ports, effects))
    starter = TurnStarter(
        TurnParts(
            db.transactions, ports, effects, RateLimiter(valkey, KeyValueMetrics(registry)),
            queue, run_log, leases, fleet, threads, frames,
            controlled_determinism=False,
        ),
        limit=GENEROUS,
    )  # fmt: skip
    history, streams = (
        History(db.transactions, threads, cards),
        RunStreams(db.transactions, (run_log, tail), leases, metrics, bench_doubles.silence),
    )
    routers = tuple(
        router
        for mount in (person_mount(ports), operator_mount(ports))
        for router in (
            build_threads_router((threads, history), mount),
            build_turns_router((starter, streams), mount),
            build_clarifications_router(clarifications, mount),
        )
    )
    await fleet.alive("bench-worker")
    try:
        async with client_of(build_probe_app(extra=routers).app) as http:
            yield TurnBench(
                http, db, valkey, model, queue, terms, parts, run_slot, meetings,
                (registry, spans), tools, catalog, ports, upload_bench, starter,
            )  # fmt: skip
            await queue.settle()
    finally:
        await tail.close()
        await runs.close()
