"""Indexes built on a table in use: writers go on, a broken build is started over."""

import asyncio
from collections.abc import AsyncIterator, Callable

import pytest
import pytest_asyncio
from alembic.config import Config
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from psycopg.errors import LockNotAvailable, UniqueViolation
from sqlalchemy import Connection, NullPool, make_url, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from gorbusha.composition.metadata import application_metadata
from gorbusha.core.db import migrations
from gorbusha.core.db.engines import DRIVER
from gorbusha.core.db.migration_indexes import create_index_concurrently, drop_index_concurrently
from tests.harness.migrations import migration_targets
from tests.harness.run_slot import RunSlot

TABLE = "probe_index_build"
CREATE_TABLE = text("CREATE TABLE probe_index_build (number integer)")
DROP_TABLE = text("DROP TABLE probe_index_build")
ADD_ROWS = text("INSERT INTO probe_index_build VALUES (1), (1), (2)")
ADD_COLUMN = text("ALTER TABLE probe_index_build ADD COLUMN IF NOT EXISTS extra integer")
INDEX = "ix_probe_index_build_number"
STATE = text("SELECT indisvalid FROM pg_index WHERE indexrelid = to_regclass('public.' || :name)")


@pytest_asyncio.fixture
async def engine(run_slot: RunSlot) -> AsyncIterator[AsyncEngine]:
    """The migration role's engine over a table of a few rows, dropped after the test."""
    url = run_slot.claimed.targets().migration.url().get_secret_value()
    engine = create_async_engine(make_url(url).set(drivername=DRIVER), poolclass=NullPool)
    async with engine.begin() as connection:
        await connection.execute(CREATE_TABLE)
        await connection.execute(ADD_ROWS)
    yield engine
    async with engine.begin() as connection:
        await connection.execute(DROP_TABLE)
    await engine.dispose()


async def as_revision(engine: AsyncEngine, step: Callable[[], None]) -> str:
    """Run the step as Alembic runs a revision; the `lock_timeout` it left behind."""

    def run(connection: Connection) -> str:
        connection.execute(text("SELECT set_config('lock_timeout', '2s', false)"))
        connection.commit()
        context = MigrationContext.configure(connection, opts={"transaction_per_migration": True})
        with context.begin_transaction(_per_migration=True), Operations.context(context):
            step()
        return str(connection.scalar(text("SELECT current_setting('lock_timeout')")))

    async with engine.connect() as connection:
        return await connection.run_sync(run)


async def index_is_valid(engine: AsyncEngine) -> bool | None:
    async with engine.connect() as connection:
        valid: bool | None = await connection.scalar(STATE, {"name": INDEX})
        return valid


def build(*, unique: bool = False) -> Callable[[], None]:
    return lambda: create_index_concurrently(INDEX, TABLE, ("number",), unique=unique)


async def test_an_open_write_does_not_stop_and_is_not_stopped(engine: AsyncEngine) -> None:
    async with engine.connect() as writer:
        await writer.execute(ADD_ROWS)
        building = asyncio.create_task(as_revision(engine, build()))
        await asyncio.sleep(0.5)
        waits_for_the_open_write = not building.done()
        async with engine.begin() as another, asyncio.timeout(1):
            await another.execute(ADD_ROWS)
        await writer.commit()

    assert await building == "2s"
    assert waits_for_the_open_write
    assert await index_is_valid(engine) is True


async def test_a_build_that_broke_off_is_dropped_and_started_over(engine: AsyncEngine) -> None:
    with pytest.raises(IntegrityError) as broken:
        await as_revision(engine, build(unique=True))
    after_failure = await index_is_valid(engine)

    await as_revision(engine, build())
    await as_revision(engine, build())

    assert isinstance(broken.value.orig, UniqueViolation)
    assert after_failure is False
    assert await index_is_valid(engine) is True


async def test_an_index_is_dropped_once_and_again(engine: AsyncEngine) -> None:
    await as_revision(engine, build())

    await as_revision(engine, lambda: drop_index_concurrently(INDEX))
    await as_revision(engine, lambda: drop_index_concurrently(INDEX))

    assert await index_is_valid(engine) is None


async def test_a_migration_refused_a_lock_waits_and_runs_again(
    engine: AsyncEngine, run_slot: RunSlot, monkeypatch: pytest.MonkeyPatch
) -> None:
    [target] = migration_targets(run_slot.claimed)
    monkeypatch.setattr(migrations, "LOCK_RETRY_PAUSES_SECONDS", (0.1, 0.1))
    holder = await engine.connect()
    await holder.execute(ADD_ROWS)
    attempts: list[int] = []
    tried_again = asyncio.Event()

    def alter(config: Config, _revision: str) -> None:
        attempts.append(len(attempts))
        if len(attempts) > 1:
            tried_again.set()
        connection: Connection = config.attributes[migrations.CONNECTION_ATTRIBUTE]
        connection.execute(text("SET lock_timeout = '100ms'"))
        connection.execute(ADD_COLUMN)
        connection.commit()

    async def release_after_the_first_refusal() -> None:
        await tried_again.wait()
        await holder.close()

    releasing = asyncio.create_task(release_after_the_first_refusal())
    await migrations._run(target, application_metadata(), alter, "head")
    await releasing

    assert len(attempts) in {2, 3}


async def test_a_lock_that_is_never_given_fails_the_run(
    engine: AsyncEngine, run_slot: RunSlot, monkeypatch: pytest.MonkeyPatch
) -> None:
    del engine
    [target] = migration_targets(run_slot.claimed)
    monkeypatch.setattr(migrations, "LOCK_RETRY_PAUSES_SECONDS", (0.01,))
    refusal = OperationalError("ALTER", {}, LockNotAvailable())
    attempts = 0

    def refused(_config: object, _revision: str) -> None:
        nonlocal attempts
        attempts += 1
        raise refusal

    with pytest.raises(OperationalError):
        await migrations._run(target, application_metadata(), refused, "head")

    assert attempts == 2
