"""One Alembic history applied to the database (ADR 0010, 0094).

The run's slot is already at the head: the harness upgraded it with the production
runner and will downgrade it to the base at the end.
"""

import asyncio
from types import ModuleType

from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext, RevisionStep
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, NullPool, make_url
from sqlalchemy.ext.asyncio import create_async_engine

from gorbusha.composition.metadata import application_metadata
from gorbusha.core.db.engines import DRIVER
from gorbusha.core.db.migrations import (
    MIGRATION_LOCK_KEY,
    MigrationHistory,
    RevisionState,
    alembic_config,
    current_revision,
    upgrade,
)
from gorbusha.core.db.partitions.policy import is_model_table
from tests.harness.migrations import migration_targets
from tests.harness.run_slot import RunSlot

LOCK_WAIT_SECONDS = 0.5


def revision_modules() -> list[ModuleType]:
    """The module of every revision in the history shipped with the package."""
    script = ScriptDirectory.from_config(alembic_config())
    return [revision.module for revision in script.walk_revisions()]


async def test_the_database_is_at_the_head(run_slot: RunSlot) -> None:
    [target] = migration_targets(run_slot.claimed)

    assert await current_revision(target) == MigrationHistory.load().head


async def test_the_models_match_the_migrated_schema(run_slot: RunSlot) -> None:
    url = run_slot.claimed.targets().migration.url().get_secret_value()
    engine = create_async_engine(make_url(url).set(drivername=DRIVER), poolclass=NullPool)
    expected = application_metadata()

    def differences(connection: Connection) -> list[object]:
        opts = {"compare_server_default": True, "include_name": is_model_table}
        context = MigrationContext.configure(connection, opts=opts)
        return list(compare_metadata(context, expected))

    try:
        async with engine.connect() as connection:
            found = await connection.run_sync(differences)
    finally:
        await engine.dispose()

    assert found == []


def test_every_revision_has_both_steps() -> None:
    modules = revision_modules()

    assert modules
    for module in modules:
        assert callable(module.upgrade), module.__name__
        assert callable(module.downgrade), module.__name__


async def test_a_second_run_waits_for_the_first(run_slot: RunSlot) -> None:
    holder = run_slot.claimed.connection
    [target] = migration_targets(run_slot.claimed)
    await holder.execute("SELECT pg_advisory_lock(%s)", (MIGRATION_LOCK_KEY,))
    try:
        second = asyncio.create_task(upgrade([target], application_metadata()))
        await asyncio.sleep(LOCK_WAIT_SECONDS)
        waited = not second.done()
    finally:
        await holder.execute("SELECT pg_advisory_unlock(%s)", (MIGRATION_LOCK_KEY,))
    await asyncio.wait_for(second, timeout=10)

    assert waited


def test_a_revision_is_at_the_head_newer_or_behind() -> None:
    history = MigrationHistory(head="b2", revisions=frozenset({"a1", "b2"}))

    assert history.state_of("b2") is RevisionState.AT_HEAD
    assert history.state_of("a1") is RevisionState.BEHIND
    assert history.state_of(None) is RevisionState.BEHIND
    assert history.state_of("c3") is RevisionState.NEWER


def test_alembic_names_every_step_in_its_log_line() -> None:
    script = ScriptDirectory.from_config(alembic_config())

    for revision in script.walk_revisions():
        for is_upgrade, name in ((True, "upgrade"), (False, "downgrade")):
            step = RevisionStep(script.revision_map, revision, is_upgrade)
            assert str(step).startswith(f"{name} ")
