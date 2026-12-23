"""Leo over the real platform of a worker process: every slice, every tool, one swapped model.

The agent slice is built by its own module over the platform's services with four things
replaced: the AI port notes each call, sign-in and the person's plan come from the evaluation,
and a queued run is driven in this process at once. Admission, context, routing, rounds, the
Action Gateway, continuations and the tools of every slice are production's own code over the
run's slot of the test database.
"""

import asyncio
import contextlib
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Collection, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from typing import Any, Final, cast
from uuid import UUID

import httpx
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.composition.features import FEATURES
from gorbusha.composition.platform import Platform
from gorbusha.core.ai.transport.http_calls import Json
from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts
from gorbusha.core.kv.connection import REDIS_FAILURES
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.ports.keys import PortBinding, PortKey
from gorbusha.core.tasks.declaration import TaskDeclaration, TaskHandler
from gorbusha.core.tasks.payloads import TaskPayload
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.core.tasks.sender import TaskSender
from gorbusha.features.agent.application.eval_world import EvalTerms
from gorbusha.features.agent.application.fleet_presence import present_in_fleet
from gorbusha.features.agent.domain.stream import EventKind
from gorbusha.features.agent.infrastructure.fleet import Fleet
from gorbusha.features.agent.infrastructure.run_keys import lease_key, log_key
from gorbusha.features.agent.infrastructure.run_log import event_of, streams_of
from gorbusha.features.agent.module import AGENT
from gorbusha.features.billing.contracts import ENTITLEMENTS, TOKEN_ALLOWANCE
from gorbusha.features.identity.contracts import (
    ACCOUNT_PROFILE_READER,
    AUTHENTICATOR,
    CONSENT_READER,
    AccountProfile,
)
from tests.composition.platform_bench import platform_over_slot
from tests.core.web.probe_app import build_probe_app, client_of
from tests.evals.leo.turns import RecordedModel, Trace
from tests.features.billing.people_bench import BearerOfTheTest, bearer
from tests.harness.run_slot import RunSlot
from tests.harness.settings import HarnessSettings

PERSON: Final = "Anna Petrova"
TURN_LIMIT: Final = 600.0
ENDS: Final = frozenset({EventKind.RUN_COMPLETED, EventKind.RUN_FAILED, EventKind.RUN_PAUSED})


@dataclass
class Languages:
    """Each person's profile: the evaluation's name and the language of their questions."""

    by_person: dict[UUID, str] = field(default_factory=dict)

    async def profile(self, session: AsyncSession, user_id: UUID) -> AccountProfile | None:
        del session
        return AccountProfile(PERSON, self.by_person.get(user_id, "en"), "Europe/Moscow")

    async def names(self, session: AsyncSession, user_ids: Collection[UUID]) -> Mapping[UUID, str]:
        del session
        return dict.fromkeys(user_ids, PERSON)


class LayeredPorts(PortDirectory):
    """The platform's ports with a few implementations of the evaluation in front."""

    def __init__(self, platform: PortDirectory, bindings: Collection[PortBinding[Any]]) -> None:
        super().__init__()
        self._platform = platform
        self._front = {binding.key.name: binding.implementation for binding in bindings}

    def get[P](self, key: PortKey[P]) -> P:
        found = self._front.get(key.name)
        return cast("P", found) if found is not None else self._platform.get(key)

    def all[P](self, key: PortKey[P]) -> tuple[P, ...]:
        found = self._front.get(key.name)
        return (cast("P", found),) if found is not None else self._platform.all(key)


class InProcessQueue:
    """The `agent` queue of the evaluation: a sent run starts in this process at once.

    Titles and compaction are other queues' work and are dropped: they answer nobody and
    would spend the evaluation's budget.
    """

    def __init__(self, traces: dict[UUID | None, Trace], valkey: Redis) -> None:
        self.handlers: dict[str, TaskHandler[Any]] = {}
        self._traces, self._valkey = traces, valkey
        self._running: set[asyncio.Task[None]] = set()
        self._workers: dict[UUID, asyncio.Task[None]] = {}
        self.asked: dict[UUID, float] = {}
        self.failures: list[BaseException] = []

    async def send[P: TaskPayload](self, task: TaskDeclaration[P], payload: P) -> str:
        if task.queue is not TaskQueue.AGENT:
            return "dropped"
        run_id, user = getattr(payload, "run_id", None), getattr(payload, "user_id", None)
        if isinstance(run_id, UUID) and run_id not in self._traces:
            asked = self.asked.get(user) if user is not None else None
            self._traces[run_id] = Trace(run_id, asked or time.monotonic())
            _ = self._spawn(self._follow(self._traces[run_id]))
        worker = self._spawn(self.handlers[task.name].handle(payload))
        if isinstance(run_id, UUID):
            self._workers[run_id] = worker
        return f"in-process-{uuid.uuid4().hex}"

    async def kill(self, run_id: UUID, thread: UUID) -> None:
        """The run's worker dies on the spot; its lease ends as if its time had passed."""
        worker = self._workers.pop(run_id)
        worker.cancel()
        await asyncio.gather(worker, return_exceptions=True)
        await self._valkey.delete(lease_key(thread))

    async def _follow(self, trace: Trace) -> None:
        """Stamp each event as a client that never lags would see it."""
        key, last = log_key(trace.run_id), "0-0"
        while time.monotonic() - trace.asked < TURN_LIMIT:
            try:
                reply = await self._valkey.xread({key: last}, block=250)
            except REDIS_FAILURES:
                # Клиент человека переживает сбой Valkey: переподключается и читает дальше.
                await asyncio.sleep(0.1)
                continue
            now = time.monotonic()
            for entries in streams_of(reply).values():
                for entry in entries:
                    last = entry[0]
                    trace.events.append((now, event_of(entry)))
            if trace.events and trace.events[-1][1].kind in (
                EventKind.RUN_COMPLETED, EventKind.RUN_FAILED,
            ):  # fmt: skip
                return

    def _spawn(self, work: Awaitable[None]) -> asyncio.Task[None]:
        async def guarded() -> None:
            try:
                await work
            except Exception as error:
                self.failures.append(error)
                raise

        task = asyncio.create_task(guarded())
        self._running.add(task)
        task.add_done_callback(self._running.discard)
        return task

    async def close(self) -> None:
        for task in tuple(self._running):
            task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await asyncio.gather(*self._running, return_exceptions=True)


@dataclass
class LeoBench:
    """The person's side of Leo: threads, questions, cards, and the trace of every run."""

    http: httpx.AsyncClient
    platform: Platform
    model: RecordedModel
    queue: InProcessQueue
    languages: Languages
    traces: dict[UUID | None, Trace]

    async def thread(self, user: UUID, org: UUID) -> str:
        """A new thread of the person in the account."""
        answer = await self.http.post(
            "/v1/agent/threads",
            json={"scope": {"kind": "workspace", "workspace_id": str(org)}},
            headers=bearer(user) | {"Idempotency-Key": uuid.uuid4().hex},
        )
        answer.raise_for_status()
        return str(answer.json()["id"])

    async def ask(self, user: UUID, thread: str, text: str, page: str) -> Trace:
        """One question; the run's trace once it ended or paused."""
        known = set(self.traces)
        self.queue.asked[user] = time.monotonic()
        answer = await self.http.post(
            f"/v1/agent/threads/{thread}/turns",
            json={
                "text": text, "surface": {"path": page},
                "locale": self.languages.by_person.get(user),
            },
            headers=bearer(user) | {"Idempotency-Key": uuid.uuid4().hex},
            timeout=TURN_LIMIT,
        )  # fmt: skip
        answer.raise_for_status()
        run = next(
            UUID(str(json_of(line)["run_id"]))
            for line in answer.text.splitlines()
            if line.startswith("data: ") and '"run_id"' in line
        )
        trace = self.traces[run]
        assert run not in known
        await self.settled(trace)
        return trace

    async def decide(
        self, user: UUID, trace: Trace, *, approve: bool = True, presses: int = 1
    ) -> None:
        """Decide every card the run waits for, and follow the run to its next stop; more than
        one press at once is an impatient person, whose first press alone counts."""
        cards = await self.http.get(
            "/v1/agent/actions", params={"status": "proposed"}, headers=bearer(user)
        )
        cards.raise_for_status()
        verb = "approve" if approve else "reject"
        seen = len(trace.events)
        for card in cards.json()["items"]:
            pressed = [
                self.http.post(
                    f"/v1/agent/actions/{card['id']}/{verb}",
                    json={"nonce": card["nonce"]}, headers=bearer(user), timeout=TURN_LIMIT,
                )
                for _ in range(presses)
            ]  # fmt: skip
            answers = await asyncio.gather(*pressed)
            assert any(answer.is_success for answer in answers), answers[0].text
        await self.settled(trace, after=seen)

    @staticmethod
    async def settled(trace: Trace, after: int = 0) -> None:
        """Wait until the run ended, or paused with nothing after the pause."""
        while time.monotonic() - trace.asked < TURN_LIMIT:
            if len(trace.events) > after and trace.events[-1][1].kind in ENDS:
                return
            await asyncio.sleep(0.02)


def json_of(line: str) -> Json:
    """The JSON of one SSE data line."""
    return cast("Json", httpx.Response(200, content=line.removeprefix("data: ")).json())


@asynccontextmanager
async def leo_bench(
    run_slot: RunSlot, settings: HarnessSettings, overrides: Mapping[str, str]
) -> AsyncIterator[LeoBench]:
    """The platform with the evaluated agent slice, one worker alive in its fleet."""
    traces: dict[UUID | None, Trace] = {}
    languages, terms = Languages(), EvalTerms()
    made: dict[str, Any] = {}

    @asynccontextmanager
    async def build(services: CoreServices) -> AsyncIterator[FeatureParts]:
        model = RecordedModel(services.ai, traces)
        queue = InProcessQueue(traces, services.valkey)
        ports = LayeredPorts(
            services.ports,
            [
                AUTHENTICATOR.bind(BearerOfTheTest()), TOKEN_ALLOWANCE.bind(terms),
                ENTITLEMENTS.bind(terms), CONSENT_READER.bind(terms),
                ACCOUNT_PROFILE_READER.bind(languages),
            ],
        )  # fmt: skip
        evaluated = replace(
            services, ai=cast("Any", model), tasks=cast("TaskSender", queue), ports=ports
        )
        async with AGENT.build(evaluated) as parts:
            queue.handlers = {handler.task.name: handler for handler in parts.task_handlers}
            made.update(model=model, queue=queue, routers=parts.http_routers)
            try:
                yield parts
            finally:
                await queue.close()

    features: list[FeatureModule] = [
        replace(AGENT, build=build) if feature is AGENT else feature for feature in FEATURES
    ]
    async with platform_over_slot(
        run_slot, settings, features, ProcessRole.WORKERS, overrides
    ) as opened:
        app = build_probe_app(extra=made["routers"]).app
        async with (
            present_in_fleet(Fleet(opened.platform.services.valkey)),
            client_of(app) as http,
        ):
            yield LeoBench(http, opened.platform, made["model"], made["queue"], languages, traces)
