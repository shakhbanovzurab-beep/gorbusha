"""The application's database access over the run's slot, as a process builds it.

The engine reaches the slot's database through PgBouncer under the application role, the
same path production takes; the gate has verified it. A test that writes application data
takes the function fixture `db`, which empties the tables after it.
"""

import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass

import pytest_asyncio
from opentelemetry.sdk.trace import TracerProvider
from prometheus_client import CollectorRegistry
from pydantic import SecretStr

from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.db.database_checks import DatabaseGate
from gorbusha.core.db.engines import DatabaseProfile, Databases
from gorbusha.core.db.metrics import DatabaseMetrics
from gorbusha.core.db.migrations import MigrationHistory
from gorbusha.core.db.transactions import Transactions
from tests.harness.migrations import clear_database
from tests.harness.run_slot import RunSlot


@dataclass(frozen=True, slots=True)
class DatabaseAccess:
    """Engines, gate and transactions of an `api` process over the slot."""

    databases: Databases
    gate: DatabaseGate
    transactions: Transactions
    metrics: DatabaseMetrics
    registry: CollectorRegistry


def slot_url(run_slot: RunSlot) -> SecretStr:
    """The slot's application-role address, through PgBouncer."""
    return run_slot.claimed.targets().application.url()


@dataclass(frozen=True, slots=True)
class ProcessShape:
    """What differs between the processes a test builds: role, pool, tracing, history, time."""

    role: ProcessRole = ProcessRole.API
    profile: DatabaseProfile | None = None
    tracer_provider: TracerProvider | None = None
    history: MigrationHistory | None = None
    clock: Callable[[], float] = time.monotonic


@asynccontextmanager
async def open_database_access(
    url: SecretStr, shape: ProcessShape | None = None
) -> AsyncIterator[DatabaseAccess]:
    """Database access of a process over the address, gate not yet run; disposed after."""
    process = shape or ProcessShape()
    registry = CollectorRegistry()
    metrics = DatabaseMetrics(registry)
    databases = Databases.create(
        url, process.role, profile=process.profile, tracer_provider=process.tracer_provider
    )
    history = process.history or MigrationHistory.load()
    gate = DatabaseGate(databases, history, metrics, process.clock)
    try:
        yield DatabaseAccess(
            databases=databases,
            gate=gate,
            transactions=Transactions(databases, gate, metrics),
            metrics=metrics,
            registry=registry,
        )
    finally:
        await databases.dispose()


@pytest_asyncio.fixture(scope="session")
async def database_access(run_slot: RunSlot) -> AsyncIterator[DatabaseAccess]:
    """One verified database access for the whole run; disposed before the slot downgrades."""
    async with open_database_access(slot_url(run_slot)) as access:
        await access.gate.verify_at_start()
        yield access


@pytest_asyncio.fixture
async def db(run_slot: RunSlot, database_access: DatabaseAccess) -> AsyncIterator[DatabaseAccess]:
    """The run's database access for a test that writes data; the tables are emptied after it."""
    try:
        yield database_access
    finally:
        await clear_database(run_slot.claimed)


@pytest_asyncio.fixture
async def workers(run_slot: RunSlot) -> AsyncIterator[DatabaseAccess]:
    """A worker's database access: only its role may open sweeps over every account."""
    shape = ProcessShape(role=ProcessRole.WORKERS)
    async with open_database_access(slot_url(run_slot), shape) as access:
        await access.gate.verify_at_start()
        yield access
