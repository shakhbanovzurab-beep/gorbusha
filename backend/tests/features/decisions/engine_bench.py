"""Doubles around the Decision Layer's engine: Jev, the stored policies, the terms, the records."""

import asyncio
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from prometheus_client import CollectorRegistry

from gorbusha.core.agent_tools.spec import Reversibility
from gorbusha.core.ai.calls import CallContext, ModelRef, ModelRoute, Provider
from gorbusha.core.ai.decisions import Answer, Decision, DecisionRequest, NoulAnswer, ScoreAnswer
from gorbusha.core.ai.errors import AiCallError, AiFailure
from gorbusha.core.ai.results import Usage
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.decisions.application.asking import Asker
from gorbusha.features.decisions.application.engine import DecisionEngine
from gorbusha.features.decisions.application.in_force import PoliciesInForce
from gorbusha.features.decisions.application.recording import Recorder
from gorbusha.features.decisions.contracts import CardFacts, CardFriction, DecisionCall
from gorbusha.features.decisions.domain.outcomes import Subject, SubjectKind
from gorbusha.features.decisions.domain.policies import policies_by_key
from gorbusha.features.decisions.domain.policy import Policy
from gorbusha.features.decisions.domain.stored_policies import StoredPolicy
from gorbusha.features.decisions.domain.verdicts import Cut
from gorbusha.features.decisions.infrastructure.metrics import DecisionMetrics

JEV = ModelRef(Provider.OPENROUTER, "typesafe/jev-1.13")
NOW = datetime(2026, 10, 27, 9, tzinfo=UTC)
FRICTION_CUTS = {"matches": Cut(lower=0.5, upper=0.6), "wide": Cut(lower=0.4, upper=0.5)}


async def jev_route() -> ModelRoute:
    """The bench's route: Jev, pinned."""
    return ModelRoute(JEV)


@dataclass
class ScriptedJev:
    """Jev as the port: answers, a delay, or a failure; every request kept."""

    answers: Mapping[str, Answer] = field(default_factory=dict)
    delay: timedelta = timedelta(0)
    failure: AiFailure | None = None
    asked: list[tuple[CallContext, DecisionRequest]] = field(default_factory=list)

    async def decide(
        self, context: CallContext, route: ModelRoute, request: DecisionRequest
    ) -> Decision:
        """The scripted answer to every question asked, after the delay."""
        self.asked.append((context, request))
        await asyncio.sleep(self.delay.total_seconds())
        if self.failure is not None:
            raise AiCallError(self.failure)
        picked = {name: self.answers[name] for name in request.questions if name in self.answers}
        return Decision(picked, JEV, "typesafe/jev-1.13-20260917", "gen-1", Usage(input_tokens=600))


@dataclass
class Store:
    """The versions in force as a test sets them."""

    stored: list[StoredPolicy] = field(default_factory=list)

    async def in_force(self) -> Sequence[StoredPolicy]:
        """What the test stored."""
        return list(self.stored)


@dataclass
class Terms:
    """Whether Jev's endpoint keeps nothing, as the test says."""

    keeps_nothing: bool = True

    async def zero_retention(self) -> bool:
        """The test's answer."""
        return self.keeps_nothing

    async def endpoints(self) -> tuple[str, ...]:
        """Jev's zero-retention endpoint while the test says it keeps nothing."""
        return ("typesafe/zdr",) if self.keeps_nothing else ()


@dataclass
class Rows:
    """The rows the engine would write."""

    decisions: list[dict[str, Any]] = field(default_factory=list)
    outcomes: list[dict[str, Any]] = field(default_factory=list)

    def add_decision(self, row: dict[str, Any]) -> None:
        """Keep a decision's row."""
        self.decisions.append(row)

    def add_outcome(self, row: dict[str, Any]) -> None:
        """Keep an outcome's row."""
        self.outcomes.append(row)


@dataclass
class Bench:
    """An engine over doubles, and what a test inspects."""

    engine: DecisionEngine
    jev: ScriptedJev
    store: Store
    terms: Terms
    rows: Rows
    registry: CollectorRegistry
    spans: InMemorySpanExporter

    def sample(self, name: str, **labels: str) -> float:
        """A metric's value, 0 when absent."""
        return self.registry.get_sample_value(name, labels) or 0.0


def stored(
    policy: Policy[Any, Any], state: str, cuts: Mapping[str, Cut], revision: int = 1
) -> StoredPolicy:
    """A version in force as the database keeps it."""
    return StoredPolicy(policy.point, policy.version, state, revision, policy.digest(), cuts)


def bench(
    *stored_policies: StoredPolicy,
    max_in_flight: int = 8,
    known: Sequence[Policy[Any, Any]] = (),
) -> Bench:
    """An engine whose versions in force are `stored_policies`; `known` adds versions the
    code has beyond this image's, as a later image would."""
    registry = CollectorRegistry()
    metrics = DecisionMetrics(registry)
    jev, store, terms, rows = ScriptedJev(), Store(list(stored_policies)), Terms(), Rows()
    spans = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(spans))
    recorder = Recorder(rows, terms, metrics, lambda: NOW, b"state-key")
    engine = DecisionEngine(
        (
            PoliciesInForce(store, policies_by_key() | {p.key: p for p in known}),
            Asker(jev, jev_route, terms.endpoints),
            recorder,
        ),
        (metrics, provider.get_tracer("test")),
        max_in_flight=max_in_flight,
    )
    return Bench(engine, jev, store, terms, rows, registry, spans)


def card_call(
    rule: CardFriction = CardFriction.STANDARD,
    *,
    consent: bool = True,
    reversibility: Reversibility = Reversibility.REVERSIBLE,
) -> DecisionCall[CardFacts, CardFriction]:
    """A friction decision for one person's card."""
    facts = CardFacts(
        tool="tasks.create", toolset="tasks", reversibility=reversibility, items=2,
        other_space=False, rounds=1, request="Создай две задачи на завтра",
        card="Создать задачи: «Отчёт», «Звонок»",
    )  # fmt: skip
    subject = Subject(SubjectKind.ACTION, uuid.uuid4())
    scope = TenancyScope(uuid.uuid4())
    return DecisionCall(scope, consent, subject, facts, rule, "ru")


def matching(*, narrow: bool = True) -> dict[str, Answer]:
    """Jev's answers to friction: the action matches; narrow or wide."""
    levels = (
        {"0": 0.9, "1": 0.1, "2": 0.0, "3": 0.0}
        if narrow
        else {"0": 0.0, "1": 0.1, "2": 0.6, "3": 0.3}
    )
    return {
        "matches_request": NoulAnswer(0.95),
        "reach": ScoreAnswer(0.1 if narrow else 2.2, 0.9, levels),
    }
