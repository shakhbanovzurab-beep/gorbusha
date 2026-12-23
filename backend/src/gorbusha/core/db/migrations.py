"""Alembic: one linear history applied to the database (ADR 0010, 0094, §17).

Migrations run under the migration role over a direct connection — PgBouncer is only for
the application. A session advisory lock keeps two runs from
interleaving, and `lock_timeout` stops a DDL statement that would queue every query of
a busy table behind it. Such a statement let the queue go and is tried again after a pause:
each revision is its own transaction, so a new run continues at the one that was refused.
Any other failure stops the run at once.
"""

import asyncio
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final, Self

import structlog
from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from psycopg.errors import LockNotAvailable
from pydantic import SecretStr
from sqlalchemy import Connection, MetaData, NullPool, make_url, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from gorbusha.core.db.engines import CONNECT_TIMEOUT_SECONDS, DRIVER

SCRIPT_LOCATION: Final = "gorbusha:migrations"
TARGET_ATTRIBUTE: Final = "gorbusha.target"
METADATA_ATTRIBUTE: Final = "gorbusha.metadata"
CONNECTION_ATTRIBUTE: Final = "connection"
# «ShosaiMg» в ASCII: один ключ у всех запусков миграций базы.
MIGRATION_LOCK_KEY: Final = 0x5368_6F73_6169_4D67
# Столько запросы людей простоят в очереди за DDL в худшем случае; затем пауза и новая попытка.
LOCK_TIMEOUT: Final = "2s"
LOCK_RETRY_PAUSES_SECONDS: Final = (2, 5, 10, 20, 30)
APPLICATION_NAME: Final = "gorbusha-migrate"

log = structlog.stdlib.get_logger(__name__)

type AlembicCommand = Callable[[Config, str], None]


@dataclass(frozen=True, slots=True)
class MigrationTarget:
    """The database as the migration role sees it, and the role of the application."""

    url: SecretStr
    application_role: str


class RevisionState(StrEnum):
    """Where a database's revision stands against the history this code carries."""

    AT_HEAD = "at_head"
    # Ревизия неизвестна этой истории — значит, её применил более новый релиз: миграции
    # только расширяют схему (§17), и откат образа обязан стартовать (решение F1-D7).
    NEWER = "newer"
    BEHIND = "behind"


@dataclass(frozen=True, slots=True)
class MigrationHistory:
    """The head of the code's history and every revision it knows."""

    head: str
    revisions: frozenset[str]

    @classmethod
    def load(cls) -> Self:
        """Read the history from the scripts shipped in the package."""
        script = ScriptDirectory.from_config(alembic_config())
        head = script.get_current_head()
        if head is None:
            message = "в истории миграций нет ревизий"
            raise RuntimeError(message)
        return cls(head, frozenset(rev.revision for rev in script.walk_revisions()))

    def state_of(self, revision: str | None) -> RevisionState:
        """At the head, newer than this code, or behind it (including no revision at all)."""
        if revision == self.head:
            return RevisionState.AT_HEAD
        if revision is not None and revision not in self.revisions:
            return RevisionState.NEWER
        return RevisionState.BEHIND


def alembic_config() -> Config:
    """The configuration of the runner: the scripts are package data of `gorbusha`."""
    config = Config()
    config.set_main_option("script_location", SCRIPT_LOCATION)
    return config


async def upgrade(
    targets: Sequence[MigrationTarget], metadata: MetaData, revision: str = "head"
) -> None:
    """Upgrade the database in turn; the first failure stops the run."""
    for target in targets:
        await _run(target, metadata, command.upgrade, revision)


async def downgrade(targets: Sequence[MigrationTarget], metadata: MetaData, revision: str) -> None:
    """Downgrade the database in turn, in the order given."""
    for target in targets:
        await _run(target, metadata, command.downgrade, revision)


async def current_revision(target: MigrationTarget) -> str | None:
    """The revision the database's database is stamped with, or None before the first migration."""
    engine = _migration_engine(target)
    try:
        async with engine.connect() as connection:
            return await connection.run_sync(_read_revision)
    finally:
        await engine.dispose()


async def _run(
    target: MigrationTarget, metadata: MetaData, alembic_command: AlembicCommand, revision: str
) -> None:
    """Run the command, again after a pause while a busy table refuses its lock."""
    for pause in LOCK_RETRY_PAUSES_SECONDS:
        try:
            return await _run_once(target, metadata, alembic_command, revision)
        except OperationalError as error:
            if not isinstance(error.orig, LockNotAvailable):
                raise
            log.warning("Таблица занята, миграция повторится", pause_seconds=pause)
        await asyncio.sleep(pause)
    return await _run_once(target, metadata, alembic_command, revision)


async def _run_once(
    target: MigrationTarget, metadata: MetaData, alembic_command: AlembicCommand, revision: str
) -> None:
    engine = _migration_engine(target)
    try:
        async with engine.connect() as connection:
            await connection.run_sync(_locked, target, metadata, alembic_command, revision)
    finally:
        await engine.dispose()


def _locked(
    connection: Connection,
    target: MigrationTarget,
    metadata: MetaData,
    alembic_command: AlembicCommand,
    revision: str,
) -> None:
    # Блокировка сессионная: соединение прямое, мимо PgBouncer, и живёт весь запуск.
    connection.execute(text("SELECT pg_advisory_lock(:key)"), {"key": MIGRATION_LOCK_KEY})
    connection.execute(
        text("SELECT set_config('lock_timeout', :value, false)"), {"value": LOCK_TIMEOUT}
    )
    connection.commit()
    try:
        config = alembic_config()
        config.attributes[CONNECTION_ATTRIBUTE] = connection
        config.attributes[TARGET_ATTRIBUTE] = target
        config.attributes[METADATA_ATTRIBUTE] = metadata
        alembic_command(config, revision)
    finally:
        connection.rollback()
        connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": MIGRATION_LOCK_KEY})
        connection.commit()


def _read_revision(connection: Connection) -> str | None:
    return MigrationContext.configure(connection).get_current_revision()


def _migration_engine(target: MigrationTarget) -> AsyncEngine:
    return create_async_engine(
        make_url(target.url.get_secret_value()).set(drivername=DRIVER),
        poolclass=NullPool,
        hide_parameters=True,
        connect_args={
            "prepare_threshold": None,
            "connect_timeout": CONNECT_TIMEOUT_SECONDS,
            "application_name": APPLICATION_NAME,
        },
    )
