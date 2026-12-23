"""The run's schema and data in the claimed slot (ADR 0009, item 4).

The run upgrades the slot's database to the head before the first test and downgrades it to
the base at the end; every test leaves the application tables empty. The migration runner is
the production one, so every run also proves that each revision downgrades.
"""

from psycopg import sql

from gorbusha.composition.metadata import application_metadata
from gorbusha.core.db.migrations import MigrationTarget, downgrade, upgrade
from gorbusha.core.db.model_base import is_seeded_by_migration
from tests.harness.connections import Connection, fetch_value
from tests.harness.migration_log import MigrationLog, recorded
from tests.harness.slots import ClaimedSlot

BASE_REVISION = "base"
VERSION_TABLE = "alembic_version"
VERSION_TABLE_EXISTS_SQL = f"SELECT to_regclass('public.{VERSION_TABLE}') IS NOT NULL"


def migration_targets(claimed: ClaimedSlot) -> list[MigrationTarget]:
    """The slot's database, as the migration runner takes it."""
    targets = claimed.targets()
    return [MigrationTarget(url=targets.migration.url(), application_role=targets.application.user)]


async def migrate_slot(claimed: ClaimedSlot) -> MigrationLog:
    """Apply the whole history to the slot's database; what each revision ran."""
    log = MigrationLog()
    with recorded(log):
        await upgrade(migration_targets(claimed), application_metadata())
    return log


async def unmigrate_slot(claimed: ClaimedSlot) -> None:
    """Run every downgrade, then drop the version table Alembic leaves behind."""
    await downgrade(migration_targets(claimed), application_metadata(), BASE_REVISION)
    connection = claimed.connection
    if await fetch_value(connection, VERSION_TABLE_EXISTS_SQL):
        await connection.execute(sql.SQL("DROP TABLE {}").format(sql.Identifier(VERSION_TABLE)))


def cleared_tables() -> list[str]:
    """Application tables that tests clear: all but those a migration fills."""
    metadata = application_metadata()
    return [table.name for table in metadata.sorted_tables if not is_seeded_by_migration(table)]


async def clear_tables(connection: Connection, tables: list[str]) -> None:
    """Empty the tables in one statement; identities restart, dependants are emptied too."""
    if not tables:
        return
    names = sql.SQL(", ").join(sql.Identifier(table) for table in tables)
    await connection.execute(sql.SQL("TRUNCATE {} RESTART IDENTITY CASCADE").format(names))


async def clear_database(claimed: ClaimedSlot) -> None:
    """Empty the application tables after a test."""
    await clear_tables(claimed.connection, cleared_tables())
