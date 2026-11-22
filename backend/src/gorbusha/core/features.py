"""What a slice contributes to the backend: one `FeatureModule` per slice (target architecture §5).

Composition lists the modules explicitly (`composition/features.py`) and wires them into
every role; nothing is found by importing modules. A module declares statically what
must be known before any client exists — its tables, its event classes, its production
checks and the specs of its agent tools — and builds the rest from the core services when
the process starts: HTTP and WebSocket routers, task handlers, event subscriptions,
scheduler loops, readiness probes and the handlers bound to its agent tools.

`build` is an async context manager entered at start in every role and left at stop, so
a slice opens and closes its own clients with the process (draft lesson: feature start
hooks that nothing called). Every role builds every slice: each role registers every
task (§14 rule 9), and each part is used only by the role it belongs to.
"""

import re
from collections.abc import AsyncIterator, Callable, Mapping, Sequence
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass
from typing import Any, Final

from fastapi import APIRouter
from opentelemetry.sdk.trace import TracerProvider
from prometheus_client import CollectorRegistry
from redis.asyncio import Redis

from gorbusha.core.access.shareable import ShareableResource
from gorbusha.core.account_data.spec import AccountDataSpec
from gorbusha.core.agent_tools.bindings import AgentTool
from gorbusha.core.agent_tools.catalog import AgentToolCatalog
from gorbusha.core.agent_tools.spec import ToolSpec
from gorbusha.core.ai.costs.settlement import CostSettlement
from gorbusha.core.ai.listing import ModelListing
from gorbusha.core.ai.port import AiProviders
from gorbusha.core.ai.spend.operator import SpendOperator
from gorbusha.core.cache.port import Cache
from gorbusha.core.config.gate import ProductionCheck
from gorbusha.core.config.loading import Settings
from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.config.sections import SettingsSection
from gorbusha.core.db.model_base import ModelBase
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.email.port import EmailPort
from gorbusha.core.email.templates import EmailTemplate
from gorbusha.core.events.domain_event import DomainEvent
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.events.subscriptions import EventSubscription
from gorbusha.core.exchange_rates.rates import ExchangeRates
from gorbusha.core.health.probes import DependencyProbe
from gorbusha.core.idempotency.ledger import EffectLedger
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kv.locks import DistributedLocks
from gorbusha.core.kv.rate_limits import RateLimiter
from gorbusha.core.observability.objectives import (
    InvariantMonitor,
    ServiceLevelObjective,
    TrackedLatency,
)
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.ports.keys import PortBinding, PortKey
from gorbusha.core.runtime.loops import ScheduledLoop
from gorbusha.core.schedule.jobs import DueRowSource, PeriodicJob
from gorbusha.core.storage.port import MultipartUploads, ObjectStorage
from gorbusha.core.tasks.declaration import TaskHandler
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.core.tasks.sender import TaskSender
from gorbusha.core.web.sockets import SocketGateway

FEATURE_NAME: Final = re.compile(r"[a-z][a-z0-9_]*")


@dataclass(frozen=True, slots=True)
class CoreServices:
    """What core gives a slice: the process's clients, ports and telemetry, by injection."""

    settings: Settings
    role: ProcessRole
    transactions: HomeTransactions
    tasks: TaskSender
    outbox: EventOutbox
    effects: EffectLedger
    ai: AiProviders
    # Отчёты о расходах, баланс OpenRouter и аварийный выключатель — для экранов оператора.
    ai_spend: SpendOperator
    # Модели OpenRouter с их описанием и цены в силе — для каталога studio (ADR 0074).
    ai_listing: ModelListing
    # Письма пишутся в транзакции вызывающего; отправляет их обход дома (F6-C10).
    email: EmailPort
    # Инструменты всех срезов для агента: каталог заполняется, когда срезы собраны (ADR 0029).
    agent_tools: AgentToolCatalog
    exchange_rates: ExchangeRates
    cache: Cache
    # Бакет у каждого дома свой (ADR 0044): срез берёт хранилище дома из скоупа, как транзакцию.
    objects: Mapping[Home, ObjectStorage]
    uploads: Mapping[Home, MultipartUploads]
    locks: DistributedLocks
    rate_limiter: RateLimiter
    # Сокеты шлюза ws: origin кабинета, ёмкость процесса, остановка с server.shutdown (ADR 0070).
    sockets: SocketGateway
    # Порты срезов: заполняются, когда собраны все срезы; читаются при запросе или задаче.
    ports: PortDirectory
    # Сам клиент Valkey — для собственных структур среза: очереди транскрипта, состояния встреч.
    valkey: Redis
    registry: CollectorRegistry
    tracer_provider: TracerProvider
    # Разделяемые ресурсы всех срезов: их обходит самопроверка политики доступа (inv-14).
    shareable: tuple[ShareableResource, ...] = ()


@dataclass(frozen=True, slots=True)
class QueueCompanion:
    """Work a slice runs beside the worker of one queue, for as long as it takes tasks.

    `run` opens it when the worker starts and closes it when the worker stops taking tasks,
    before the tasks it holds are drained: agent's workers say they are alive this way.
    """

    queue: TaskQueue
    run: Callable[[], AbstractAsyncContextManager[None]]


@dataclass(frozen=True, slots=True)
class FeatureParts:
    """What a slice built for this process; each role takes the parts it serves."""

    http_routers: tuple[APIRouter, ...] = ()
    ws_routers: tuple[APIRouter, ...] = ()
    task_handlers: tuple[TaskHandler[Any], ...] = ()
    subscriptions: tuple[EventSubscription[Any], ...] = ()
    loops: tuple[ScheduledLoop, ...] = ()
    probes: tuple[DependencyProbe, ...] = ()
    periodic_jobs: tuple[PeriodicJob, ...] = ()
    due_sources: tuple[DueRowSource, ...] = ()
    cost_settlements: tuple[CostSettlement, ...] = ()
    email_templates: tuple[EmailTemplate, ...] = ()
    agent_tools: tuple[AgentTool, ...] = ()
    queue_companions: tuple[QueueCompanion, ...] = ()
    # Реализации портов, которые срез предлагает другим срезам.
    provides: tuple[PortBinding[Any], ...] = ()


def combine_parts(parts: Sequence[FeatureParts]) -> FeatureParts:
    """The parts of every slice of the process, in the listed order."""
    combined = FeatureParts()
    # Срезов десятки: один цикл со сложением кортежей проще генератора на каждое поле.
    for part in parts:
        combined = FeatureParts(
            http_routers=combined.http_routers + part.http_routers,
            ws_routers=combined.ws_routers + part.ws_routers,
            task_handlers=combined.task_handlers + part.task_handlers,
            subscriptions=combined.subscriptions + part.subscriptions,
            loops=combined.loops + part.loops,
            probes=combined.probes + part.probes,
            periodic_jobs=combined.periodic_jobs + part.periodic_jobs,
            due_sources=combined.due_sources + part.due_sources,
            cost_settlements=combined.cost_settlements + part.cost_settlements,
            email_templates=combined.email_templates + part.email_templates,
            agent_tools=combined.agent_tools + part.agent_tools,
            queue_companions=combined.queue_companions + part.queue_companions,
            provides=combined.provides + part.provides,
        )
    return combined


type FeatureBuilder = Callable[[CoreServices], AbstractAsyncContextManager[FeatureParts]]


@asynccontextmanager
async def no_parts(_services: CoreServices) -> AsyncIterator[FeatureParts]:
    """The builder of a slice that only declares tables or events."""
    yield FeatureParts()


@dataclass(frozen=True, slots=True)
class FeatureModule:
    """One slice as composition sees it."""

    # Имя пакета среза в features/; уникально в бэкенде.
    name: str
    build: FeatureBuilder = no_parts
    models: tuple[type[ModelBase], ...] = ()
    events: tuple[type[DomainEvent], ...] = ()
    production_checks: tuple[ProductionCheck, ...] = ()
    # Объявления инструментов агента: статичны, как события, — их читает тест model-facing.
    agent_tools: tuple[ToolSpec[Any, Any], ...] = ()
    # Разделы настроек среза: читаются вместе с разделами ядра и проходят гейт.
    settings: tuple[type[SettingsSection], ...] = ()
    # Порты с одной реализацией, без которых срез не работает: без привязки старт стоит.
    requires: tuple[PortKey[Any], ...] = ()
    # Что срез хранит о человеке: таблицы, префиксы, внешние гранты (реестр удаления).
    account_data: tuple[AccountDataSpec, ...] = ()
    # Цели путей и мониторы инвариантов среза (§16.3, §16.4): из них рендерятся правила Prometheus.
    objectives: tuple[ServiceLevelObjective, ...] = ()
    monitors: tuple[InvariantMonitor, ...] = ()
    # Задержки, которые дашборд пути показывает без обещания и оповещений (§16.3).
    tracked: tuple[TrackedLatency, ...] = ()
    # Таблицы, строками которых делятся через политику доступа; гейт изоляции читает их (§7).
    shareable: tuple[ShareableResource, ...] = ()

    def __post_init__(self) -> None:
        if not FEATURE_NAME.fullmatch(self.name):
            message = f"имя среза {self.name!r} — имя его пакета в snake_case"
            raise ValueError(message)
