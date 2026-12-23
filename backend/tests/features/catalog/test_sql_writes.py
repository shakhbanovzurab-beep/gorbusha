"""The supplier's console changes its own rows, and the market follows (G1.6)."""

import uuid

from sqlalchemy import select

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.events.records import OutboxMessage
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.application.sql_query import SqlRunner
from gorbusha.features.catalog.contracts.events import CATALOG_EVENTS, MarkupChanged
from tests.features.catalog.test_sql import seed
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


def console(db: DatabaseAccess) -> SqlRunner:
    """The supplier's console: the runner that may write."""
    return SqlRunner(db.transactions, outbox=EventOutbox(EventTypes(CATALOG_EVENTS)))


async def test_writes_are_allowed_but_schema_changes_are_refused(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = await seed(db)
    runner = console(db)
    vendor = uuid.uuid4()

    inserted = await runner.run(
        org,
        f"INSERT INTO vendors (id, org_id, name, normalized_name) "  # noqa: S608  # nosec B608 — id фикстуры
        f"VALUES ('{vendor}', '{org}', 'Writable', 'writable')",
    )
    updated = await runner.run(
        org,
        f"UPDATE vendors SET name = 'Writable 2', normalized_name = 'writable 2' "  # noqa: S608  # nosec B608 — id фикстуры
        f"WHERE id = '{vendor}'",
    )
    deleted = await runner.run(
        org,
        f"DELETE FROM vendors WHERE id = '{vendor}'",  # noqa: S608  # nosec B608 — the fixture's own UUID
    )
    forbidden = await runner.run(org, "DELETE FROM memberships")
    split = await runner.run(org, "SELECT 1; DROP TABLE vendors")
    scope = await runner.run(
        org,
        "SELECT set_config('app.org_id', '00000000-0000-0000-0000-000000000000', true)",
    )

    assert inserted.error is None
    assert inserted.columns == ["affected"]
    assert inserted.rows == [[1]]
    assert updated.error is None
    assert updated.rows == [[1]]
    assert deleted.error is None
    assert deleted.rows == [[1]]
    assert forbidden.error in {"table_not_allowed", "query_failed"}
    assert split.error == "multiple_statements"
    assert scope.error == "function_not_allowed"
    for ddl in (
        "CREATE TABLE intruders (id integer)",
        "ALTER TABLE vendors ADD COLUMN note text",
        "ALTER TABLE vendors RENAME TO shops",
        "DROP TABLE vendors",
    ):
        answer = await runner.run(org, ddl)
        assert answer.error is not None


async def test_truncate_clears_only_the_account_rows(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    org = await seed(db)
    other = await seed(db)
    runner = console(db)

    truncated = await runner.run(org, "TRUNCATE TABLE catalog_product_aliases")
    mine = await runner.run(org, "SELECT count(*) FROM catalog_product_aliases")
    theirs = await runner.run(other, "SELECT count(*) FROM catalog_product_aliases")

    assert truncated.error is None
    assert truncated.columns == ["affected"]
    assert truncated.rows == [[2]]
    assert mine.rows == [[0]]
    assert theirs.rows == [[2]]


async def test_a_console_write_announces_the_rebuild_and_a_read_does_not(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = await seed(db)
    runner = console(db)

    await runner.run(org, "SELECT count(*) FROM product_offers")
    refused = await runner.run(org, "UPDATE product_offers SET price = 'x'")
    changed = await runner.run(org, "UPDATE product_offers SET price = price + 100")

    assert refused.error is not None
    assert changed.rows == [[2]]
    async with db.transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        events = list(
            await session.scalars(
                select(OutboxMessage.event_type).where(
                    OutboxMessage.org_id == org,
                    OutboxMessage.event_type == MarkupChanged.event_type,
                )
            )
        )
    assert len(events) == 1
