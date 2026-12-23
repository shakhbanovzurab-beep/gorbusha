"""Leo's `catalog.change_rows`: rehearsed for its card, applied once, never blind (LO-D4).

The plan rehearses the statement in a rolled-back savepoint and freezes it with the rows it
changes; nothing changes until the card is approved. The change runs once under its key, must
change exactly the rows the card showed — rows that moved make it a conflict, rolled back —
and announces the rebuild of the account's market listings. A store, and a statement that is not
a write over the allowlist, are refused at planning.
"""

import uuid
from datetime import UTC, datetime, timedelta

import sqlalchemy as sa

from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import PlannedEffect, ToolError, ToolErrorCode
from gorbusha.core.agent_tools.spec import Reversibility
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.events.records import OutboxMessage
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.channels.agent_rows import ROWS, ChangeRows, rows_tool
from gorbusha.features.catalog.contracts.events import CATALOG_EVENTS, MarkupChanged
from gorbusha.features.catalog.infrastructure.records import CatalogProduct
from tests.features.catalog.catalog_seats import (
    account,
    account_ports,
    action_items,
)
from tests.harness.database_access import DatabaseAccess

OUTBOX = EventOutbox(EventTypes(CATALOG_EVENTS))
RECATEGORISE = "UPDATE catalog_products SET category = 'smartphones' WHERE brand = 'Acme'"


def context(user: uuid.UUID, org: uuid.UUID) -> ToolContext:
    return ToolContext(
        TenancyScope(user, org), uuid.uuid4(), datetime.now(UTC) + timedelta(seconds=20)
    )


async def rebuilds(db: DatabaseAccess, org: uuid.UUID) -> int:
    """How many rebuilds of the whole market side the account's outbox announces."""
    async with db.transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        events = await session.scalars(
            sa.select(OutboxMessage.payload["markup_scope"].astext).where(
                OutboxMessage.org_id == org,
                OutboxMessage.event_type == MarkupChanged.event_type,
            )
        )
        return list(events).count("all")


async def categories(db: DatabaseAccess, org: uuid.UUID) -> list[str]:
    async with db.transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        return sorted(await session.scalars(sa.select(CatalogProduct.category)))


def test_a_row_change_always_waits_for_its_card() -> None:
    assert ROWS.reversibility is Reversibility.IRREVERSIBLE
    assert ROWS.toolset == "catalog_sql"


async def test_a_change_is_rehearsed_for_its_card_and_applied_once(db: DatabaseAccess) -> None:
    org, user = await account(db, "supplier")
    write = rows_tool(db.transactions, account_ports(), (action_items(), OUTBOX))
    call = context(user, org)

    planned = await write.plan(ChangeRows(sql=RECATEGORISE), call)
    assert isinstance(planned, PlannedEffect)
    before = await categories(db, org)
    preview = await write.preview(planned, call)
    first = await write.execute(planned, call, "action-1:0")
    again = await write.execute(planned, call, "action-1:0")

    assert before == ["phones", "phones", "phones"]
    assert planned.data == {"sql": RECATEGORISE, "rows": 3}
    assert preview.params == {"rows": 3, "sql": RECATEGORISE}
    assert first.output is not None
    assert first.output.rows == 3
    assert again.output is not None
    assert again.output.rows == 3
    assert await categories(db, org) == ["smartphones", "smartphones", "smartphones"]
    assert await rebuilds(db, org) == 1


async def test_rows_that_moved_since_the_card_make_it_a_conflict(db: DatabaseAccess) -> None:
    org, user = await account(db, "supplier")
    write = rows_tool(db.transactions, account_ports(), (action_items(), OUTBOX))
    call = context(user, org)
    planned = await write.plan(ChangeRows(sql=RECATEGORISE), call)
    assert isinstance(planned, PlannedEffect)
    async with db.transactions.begin(TenancyScope(user, org)) as session:
        await session.execute(
            sa.update(CatalogProduct).where(CatalogProduct.name == "Phone 0").values(brand="Other")
        )

    moved = await write.execute(planned, call, "action-2:0")

    assert moved.error is not None
    assert moved.error.code is ToolErrorCode.CONFLICT
    assert await categories(db, org) == ["phones", "phones", "phones"]
    assert await rebuilds(db, org) == 0


async def test_a_store_or_a_statement_outside_the_subset_is_refused_at_planning(
    db: DatabaseAccess,
) -> None:
    supplier, head = await account(db, "supplier")
    store, buyer = await account(db, "store")
    write = rows_tool(db.transactions, account_ports(), (action_items(), OUTBOX))

    by_store = await write.plan(ChangeRows(sql=RECATEGORISE), context(buyer, store))
    a_read = await write.plan(ChangeRows(sql="SELECT 1"), context(head, supplier))
    a_drop = await write.plan(
        ChangeRows(sql="DROP TABLE catalog_products"), context(head, supplier)
    )
    nothing = await write.plan(
        ChangeRows(sql="DELETE FROM catalog_products WHERE brand = 'None'"), context(head, supplier)
    )

    assert isinstance(by_store, ToolError)
    assert by_store.code is ToolErrorCode.FORBIDDEN
    assert isinstance(a_read, ToolError)
    assert a_read.code is ToolErrorCode.INVALID_ARGUMENTS
    assert isinstance(a_drop, ToolError)
    assert a_drop.code is ToolErrorCode.INVALID_ARGUMENTS
    assert isinstance(nothing, ToolError)
    assert nothing.code is ToolErrorCode.NOT_FOUND
