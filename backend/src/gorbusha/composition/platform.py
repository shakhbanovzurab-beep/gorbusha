"""The platform of one process: its clients, its task system and the slices built on them.

Steps, in order, each named when it fails (§3.11):

1. `features` — no slice is listed twice;
2. `databases` — one engine and the check of its schema: a schema behind the code stops
   the start, a database out of reach does not (F1-D8);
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
from gorbusha.composition.key_pass import key_pass
from gorbusha.composition.ports import install_ports
from gorbusha.composition.schedule import scheduled_jobs
from gorbusha.composition.startup import start_step
from gorbusha.composition.telemetry import ProcessTelemetry
from gorbusha.core.agent_tools.catalog import AgentToolCatalog
from gorbusha.core.cache.metrics import CacheMetrics
from gorbusha.core.cache.redis_cache import RedisCache
from gorbusha.core.config.loading import Settings
from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.crypto.system import secret_task_handlers
from gorbusha.core.db.database_checks import DatabaseGate, DatabaseState
from gorbusha.core.db.engines import Databases
from gorbusha.core.db.metrics import DatabaseMetrics, register_pool_occupancy
from gorbusha.core.db.migrations import MigrationHistory
from gorbusha.core.db.partitions.upkeep import PartitionMetrics
from gorbusha.core.db.slow_statements import SlowStatements
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.email.system import email_task_handlers
from gorbusha.core.events.catalog import EventCatalog, EventTypes
from gorbusha.core.events.metrics import EventMetrics
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.events.resources import EventResources
from gorbusha.core.events.system import event_task_handlers
from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts, combine_parts
from gorbusha.core.health.dependencies import database_probe, redis_probe, storage_probe
from gorbusha.core.health.probes import DependencyProbe, check_probe_names
from gorbusha.core.idempotency.batch import EffectBatch
from gorbusha.core.idempotency.ledger import EffectLedger
from gorbusha.core.idempotency.metrics import EffectKeyMetrics
from gorbusha.core.idempotency.system import effect_key_task_handlers
from gorbusha.core.kv.connection import connect_redis, connect_valkey
from gorbusha.core.kv.locks import DistributedLocks
from gorbusha.core.kv.metrics import KeyValueMetrics
from gorbusha.core.kv.rate_limits import RateLimiter
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.schedule.jobs import PeriodicJob
from gorbusha.core.schedule.partition_upkeep import partition_task_handlers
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
    # Серверы Redis-протокола по имени в метриках: их состояние снимает планировщик.
    servers: Mapping[str, Redis]


@dataclass(frozen=True, slots=True)
class _Process:
    settings: Settings
    role: ProcessRole
    telemetry: ProcessTelemetry


@dataclass(frozen=True, slots=True)
class _Database:
    databases: Databases
    gate: DatabaseGate
    transactions: Transactions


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
    objects: ObjectStorage
    uploads: MultipartUploads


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
            database = await _open_database(process, stack)
        with start_step("shared_services"):
            clients = await _open_clients(process, stack)
        with start_step("tasks"):
            tasks = build_task_system(clients.valkey, telemetry.registry, telemetry.tracer_provider)
            outbox = EventOutbox(EventTypes(platform_events(features)))
            effect_keys = EffectKeyMetrics(telemetry.registry)
            effects = EffectLedger(effect_keys)
        with start_step("ai"):
            dependencies = AiDependencies(
                database.transactions,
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
            email = open_email(settings, database.transactions, telemetry.registry)
        writers = _Writers(tasks, outbox, effects, ai, email)
        services = _core_services(process, database, clients, writers)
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
                transactions=database.transactions,
                metrics=EventMetrics(telemetry.registry),
                tracer_provider=telemetry.tracer_provider,
            )
            tasks.register(
                [
                    *event_task_handlers(events, tasks.sender),
                    *effect_key_task_handlers(database.transactions, effect_keys),
                    *partition_task_handlers(
                        database.transactions, PartitionMetrics(telemetry.registry)
                    ),
                    *secret_task_handlers(
                        key_pass(settings, database.transactions, telemetry.registry, features)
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
                features, built, services.ports, core_account_data_bindings(database.transactions)
            )
            check_account_handlers(account_data_specs(features), services.ports)
        with start_step("schedule"):
            jobs = scheduled_jobs(parts, tasks)
        with start_step("probes"):
            probes = (*_core_probes(database, clients), *parts.probes)
            check_probe_names(probes)
        servers = {"valkey": clients.valkey, "cache": clients.cache}
        yield Platform(services, tasks, events, parts, probes, jobs, servers)


async def _open_database(process: _Process, stack: AsyncExitStack) -> _Database:
    telemetry = process.telemetry
    databases = Databases.create(
        process.settings.database.database_url,
        process.role,
        tracer_provider=telemetry.tracer_provider,
    )
    stack.push_async_callback(databases.dispose)
    register_pool_occupancy(telemetry.registry, databases)
    SlowStatements(telemetry.registry).watch(databases.engine())
    metrics = DatabaseMetrics(telemetry.registry)
    gate = DatabaseGate(databases, MigrationHistory.load(), metrics)
    check = await gate.verify_at_start()
    if check.state is DatabaseState.VERIFIED:
        log.info("База проверена", revision=check.revision)
    return _Database(databases, gate, Transactions(databases, gate, metrics))


async def _open_clients(process: _Process, stack: AsyncExitStack) -> _Clients:
    settings, telemetry = process.settings, process.telemetry
    tracer = telemetry.tracer_provider
    # Имя клиента показывает роль процесса в CLIENT LIST сервера.
    client_name = f"gorbusha-{process.role.value}"
    valkey = connect_valkey(settings.shared_services, client_name, tracer)
    stack.push_async_callback(valkey.aclose)
    cache = connect_redis(settings.shared_services.redis_cache_url, client_name, tracer)
    stack.push_async_callback(cache.aclose)
    # Бакет один (ADR 0094).
    storage = settings.storage
    s3 = await stack.enter_async_context(open_s3_client(storage))
    calls = S3Calls(storage.s3_bucket, StorageMetrics(telemetry.registry), tracer)
    return _Clients(
        valkey=valkey,
        cache=cache,
        objects=S3ObjectStorage(s3, calls),
        uploads=S3MultipartUploads(s3, calls),
    )


def _core_services(
    process: _Process, database: _Database, clients: _Clients, writers: _Writers
) -> CoreServices:
    telemetry = process.telemetry
    kv_metrics = KeyValueMetrics(telemetry.registry)
    return CoreServices(
        settings=process.settings,
        role=process.role,
        transactions=database.transactions,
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


def _core_probes(database: _Database, clients: _Clients) -> tuple[DependencyProbe, ...]:
    return (
        database_probe(database.databases, database.gate),
        redis_probe("valkey", clients.valkey),
        redis_probe("cache", clients.cache),
        storage_probe(clients.objects),
    )
