"""Probes of the dependencies of a process: the database, the bucket, Valkey, the cache."""

from typing import Final

from redis.asyncio import Redis
from sqlalchemy import exc, text

from gorbusha.core.db.database_checks import DatabaseGate
from gorbusha.core.db.engines import Databases
from gorbusha.core.health.probes import DependencyProbe
from gorbusha.core.kv.connection import REDIS_FAILURES
from gorbusha.core.storage.errors import StorageRejectedError, StorageUnavailableError
from gorbusha.core.storage.port import ObjectStorage

PING_STATEMENT: Final = text("SELECT 1")
# Отказ соединения, исчерпанный пул и оборванное соединение — база недоступна.
DATABASE_FAILURES: Final = (exc.OperationalError, exc.InterfaceError, exc.TimeoutError)


DATABASE_PROBE: Final = "database"
STORAGE_PROBE: Final = "storage"


class DatabaseClosedError(Exception):
    """The start check closed the database: its schema is behind the code."""


def database_probe(databases: Databases, gate: DatabaseGate) -> DependencyProbe:
    """One statement through the process's own pool; a database the check closed is down too."""

    async def check() -> None:
        if gate.is_closed():
            message = "база закрыта проверкой схемы"
            raise DatabaseClosedError(message)
        async with databases.engine().connect() as connection:
            await connection.execute(PING_STATEMENT)

    return DependencyProbe(
        name=DATABASE_PROBE, check=check, failures=(*DATABASE_FAILURES, DatabaseClosedError)
    )


def redis_probe(name: str, client: Redis) -> DependencyProbe:
    """`PING` to a Redis-protocol server: Valkey or the cache."""
    return DependencyProbe(name=name, check=client.ping, failures=REDIS_FAILURES)


def storage_probe(storage: ObjectStorage) -> DependencyProbe:
    """`HeadBucket` on the bucket: reachable, and the credentials still open it."""
    return DependencyProbe(
        name=STORAGE_PROBE,
        check=storage.ping,
        failures=(StorageUnavailableError, StorageRejectedError),
    )
