"""The platform of one process: its clients, its task system and the slices built on them.

Steps, in order, each named when it fails (§3.11):

1. `features` — no slice is listed twice;
2. `databases` — one engine per home, the check of each home's identity and schema: another
   home's database or a schema behind the code stops the start, a home out of reach does
   not (F1-D8);
3. `shared_services` — Valkey, the cache and the bucket; none is contacted here, so an
   outage of one never stops the start (§13.2);
4. `tasks` — the brokers, the sender and the outbox of the listed event classes;
   `ai` — the AI provider port and the exchange rates, with their HTTP clients;
5. `feature:<name>` — each slice built from the core services, in the listed order;
6. `events` — the catalog with every subscription, every task registered, the agent tools
   and the ports between slices installed;
7. `schedule` — core's and every slice's periodic jobs and due-row sources, each named once
   and each with its task registered;
8. `probes` — the readiness probes of core and of every slice, each name once.

Everything opened is closed in reverse order when the block ends: slices first, then the
clients, then the engines.
"""

from collections.abc import AsyncIterator, Mapping, Sequence
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass, replace
from types import MappingProxyType

import structlog
from redis.asyncio import Redis

from gorbusha.composition.account_data import check_account_handlers, core_account_data_bindings
from gorbusha.composition.agent_tools import install_agent_tools
from gorbusha.composition.ai import AiDependencies, PlatformAi, open_ai
from gorbusha.composition.email import PlatformEmail, open_email
from gorbusha.composition.features import (
    account_data_specs,
    check_features,
    platform_events,
    shareable_resources,
)
from gorbusha.composition.ports import install_ports
from gorbusha.composition.schedule import scheduled_jobs
from gorbusha.composition.startup import start_step
from gorbusha.composition.telemetry import ProcessTelemetry
from gorbusha.core.agent_tools.catalog import AgentToolCatalog
from gorbusha.core.cache.metrics import CacheMetrics
from gorbusha.core.cache.redis_cache import RedisCache
from gorbusha.core.config.loading import Settings
from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.db.engines import HomeDatabases
from gorbusha.core.db.home_checks import HomeGate, HomeState
from gorbusha.core.db.metrics import DatabaseMetrics, register_pool_occupancy
from gorbusha.core.db.migrations import MigrationHistory
from gorbusha.core.db.partitions.system import partition_task_handlers
from gorbusha.core.db.partitions.upkeep import PartitionMetrics
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.email.system import email_task_handlers
from gorbusha.core.events.catalog import EventCatalog, EventTypes
from gorbusha.core.events.metrics import EventMetrics
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.events.resources import EventResources
from gorbusha.core.events.system import event_task_handlers
from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts, combine_parts
from gorbusha.core.health.dependencies import home_probe, redis_probe, storage_probe
from gorbusha.core.health.probes import DependencyProbe, check_probe_names
from gorbusha.core.idempotency.batch import EffectBatch
from gorbusha.core.idempotency.ledger import EffectLedger
from gorbusha.core.idempotency.metrics import EffectKeyMetrics
from gorbusha.core.idempotency.system import effect_key_task_handlers
from gorbusha.core.kernel.homes import Home, active_homes
from gorbusha.core.kv.connection import connect_redis
from gorbusha.core.kv.locks import DistributedLocks
from gorbusha.core.kv.metrics import KeyValueMetrics
from gorbusha.core.kv.rate_limits import RateLimiter
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.schedule.jobs import PeriodicJob
from gorbusha.core.storage.metrics import StorageMetrics
from gorbusha.core.storage.port import MultipartUploads, ObjectStorage
from gorbusha.core.storage.s3_client import S3Calls, open_s3_client
from gorbusha.core.storage.s3_multipart import S3MultipartUploads
from gorbusha.core.storage.s3_objects import S3ObjectStorage
from gorbusha.core.tasks.system import TaskSystem, build_task_system
from gorbusha.core.web.sockets import socket_gateway

log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class Platform:
    """What a role runs on: the core services, the tasks, the events and the slices' parts."""

    services: CoreServices
    tasks: TaskSystem
    events: EventResources
    parts: FeatureParts
    probes: tuple[DependencyProbe, ...]
    jobs: tuple[PeriodicJob, ...]


@dataclass(frozen=True, slots=True)
class _Process:
    settings: Settings
    role: ProcessRole
    telemetry: ProcessTelemetry


@dataclass(frozen=True, slots=True)
class _Homes:
    databases: HomeDatabases
    gate: HomeGate
    transactions: HomeTransactions


@dataclass(frozen=True, slots=True)
class _Writers:
    tasks: TaskSystem
    outbox: EventOutbox
    effects: EffectLedger
    ai: PlatformAi
    email: PlatformEmail


@dataclass(frozen=True, slots=True)
class _Clients:
    valkey: Redis
    cache: Redis
    objects: Mapping[Home, ObjectStorage]
    uploads: Mapping[Home, MultipartUploads]


@asynccontextmanager
async def open_platform(
    settings: Settings,
    role: ProcessRole,
    telemetry: ProcessTelemetry,
    features: Sequence[FeatureModule],
) -> AsyncIterator[Platform]:
    """Open everything a role needs, step by step; close it in reverse order after the block."""
    process = _Process(settings, role, telemetry)
    with start_step("features"):
        check_features(features)
    async with AsyncExitStack() as stack:
        with start_step("databases"):
            homes = await _open_homes(process, stack)
        with start_step("shared_services"):
            clients = await _open_clients(process, stack)
        with start_step("tasks"):
            tasks = build_task_system(clients.valkey, telemetry.registry, telemetry.tracer_provider)
            outbox = EventOutbox(EventTypes(platform_events(features)))
            effect_keys = EffectKeyMetrics(telemetry.registry)
            effects = EffectLedger(effect_keys)
        with start_step("ai"):
            dependencies = AiDependencies(
                homes.transactions,
                tasks.sender,
                effects,
                EffectBatch(effect_keys),
                clients.valkey,
                outbox,
                telemetry.registry,
                telemetry.tracer_provider,
            )
            ai = await open_ai(settings, dependencies, stack)
        with start_step("email"):
            email = open_email(settings, homes.transactions, telemetry.registry)
        writers = _Writers(tasks, outbox, effects, ai, email)
        services = _core_services(process, homes, clients, writers)
        services = replace(services, shareable=tuple(shareable_resources(features)))
        built: list[FeatureParts] = []
        for feature in features:
            with start_step(f"feature:{feature.name}"):
                built.append(await stack.enter_async_context(feature.build(services)))
        # Маршруты ссылок из писем — ядра, но api обслуживает их вместе с маршрутами срезов.
        parts = combine_parts(
            [FeatureParts(http_routers=(email.router(services.rate_limiter),)), *built]
        )
        with start_step("events"):
            events = EventResources(
                catalog=EventCatalog(platform_events(features), parts.subscriptions),
                transactions=homes.transactions,
                metrics=EventMetrics(telemetry.registry),
                tracer_provider=telemetry.tracer_provider,
            )
            tasks.register(
                [
                    *event_task_handlers(events, tasks.sender),
                    *effect_key_task_handlers(homes.transactions, effect_keys),
                    *partition_task_handlers(
                        homes.transactions, PartitionMetrics(telemetry.registry)
                    ),
                    *writers.ai.task_handlers(),
                    *email_task_handlers(email.delivery, tasks.sender),
                    *parts.task_handlers,
                ]
            )
            writers.ai.settlements.install(parts.cost_settlements)
            email.install(parts.email_templates)
            install_agent_tools(features, built, services.agent_tools)
            install_ports(
                features, built, services.ports, core_account_data_bindings(homes.transactions)
            )
            check_account_handlers(account_data_specs(features), services.ports)
        with start_step("schedule"):
            jobs = scheduled_jobs(parts, tasks)
        with start_step("probes"):
            probes = (*_core_probes(homes, clients), *parts.probes)
            check_probe_names(probes)
        yield Platform(services, tasks, events, parts, probes, jobs)


async def _open_homes(process: _Process, stack: AsyncExitStack) -> _Homes:
    telemetry = process.telemetry
    databases = HomeDatabases.create(
        {home: process.settings.homes[home].database_url for home in active_homes()},
        process.role,
        tracer_provider=telemetry.tracer_provider,
    )
    stack.push_async_callback(databases.dispose)
    register_pool_occupancy(telemetry.registry, databases)
    metrics = DatabaseMetrics(telemetry.registry)
    gate = HomeGate(databases, MigrationHistory.load(), metrics)
    for check in await gate.verify_at_start():
        if check.state is HomeState.VERIFIED:
            log.info("База дома проверена", home=check.home.value, revision=check.revision)
    return _Homes(databases, gate, HomeTransactions(databases, gate, metrics))


async def _open_clients(process: _Process, stack: AsyncExitStack) -> _Clients:
    settings, telemetry = process.settings, process.telemetry
    tracer = telemetry.tracer_provider
    # Имя клиента показывает роль процесса в CLIENT LIST сервера.
    client_name = f"gorbusha-{process.role.value}"
    valkey = connect_redis(settings.shared_services.valkey_url, client_name, tracer)
    stack.push_async_callback(valkey.aclose)
    cache = connect_redis(settings.shared_services.redis_cache_url, client_name, tracer)
    stack.push_async_callback(cache.aclose)
    # Бакет у каждого дома свой, и провайдеры могут различаться: клиент на дом (ADR 0044).
    metrics = StorageMetrics(telemetry.registry)
    objects: dict[Home, ObjectStorage] = {}
    uploads: dict[Home, MultipartUploads] = {}
    for home, storage in settings.storage.items():
        s3 = await stack.enter_async_context(open_s3_client(storage))
        calls = S3Calls(home, storage.s3_bucket, metrics, tracer)
        objects[home] = S3ObjectStorage(s3, calls)
        uploads[home] = S3MultipartUploads(s3, calls)
    return _Clients(
        valkey=valkey,
        cache=cache,
        objects=MappingProxyType(objects),
        uploads=MappingProxyType(uploads),
    )


def _core_services(
    process: _Process, homes: _Homes, clients: _Clients, writers: _Writers
) -> CoreServices:
    telemetry = process.telemetry
    kv_metrics = KeyValueMetrics(telemetry.registry)
    return CoreServices(
        settings=process.settings,
        role=process.role,
        transactions=homes.transactions,
        tasks=writers.tasks.sender,
        outbox=writers.outbox,
        effects=writers.effects,
        ai=writers.ai.providers,
        ai_spend=writers.ai.operator,
        ai_listing=writers.ai.listing,
        email=writers.email.port,
        agent_tools=AgentToolCatalog(),
        exchange_rates=writers.ai.rates,
        cache=RedisCache(clients.cache, CacheMetrics(telemetry.registry)),
        objects=clients.objects,
        uploads=clients.uploads,
        locks=DistributedLocks(clients.valkey, kv_metrics),
        rate_limiter=RateLimiter(clients.valkey, kv_metrics),
        sockets=socket_gateway(process.settings, telemetry.registry),
        ports=PortDirectory(),
        valkey=clients.valkey,
        registry=telemetry.registry,
        tracer_provider=telemetry.tracer_provider,
    )


def _core_probes(homes: _Homes, clients: _Clients) -> tuple[DependencyProbe, ...]:
    return (
        *(home_probe(home, homes.databases, homes.gate) for home in active_homes()),
        redis_probe("valkey", clients.valkey),
        redis_probe("cache", clients.cache),
        *(storage_probe(home, clients.objects[home]) for home in active_homes()),
    )
