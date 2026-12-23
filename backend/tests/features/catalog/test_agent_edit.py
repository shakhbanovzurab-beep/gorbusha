"""Leo changes a supplier's products in one batch (ADR 0098).

The plan freezes every field before and after and the card lists them; the change applies
each product once and its market listing follows. A product that is not the supplier's, an
empty change and a store are refused at planning.
"""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import sqlalchemy as sa

from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import PlannedEffect, ToolError, ToolErrorCode
from gorbusha.core.agent_tools.spec import Reversibility
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.application.product_edits import ProductEdits
from gorbusha.features.catalog.channels.agent_edit import (
    EDIT,
    EditProducts,
    ProductChange,
    edit_tool,
)
from gorbusha.features.catalog.infrastructure.market_records import MarketListing
from gorbusha.features.catalog.infrastructure.records import CatalogProduct
from tests.features.catalog.catalog_seats import account_ports, action_items, catalog_outbox
from tests.features.catalog.test_market import row, seed_store, seed_supplier
from tests.harness.database_access import DatabaseAccess


def context(org: uuid.UUID) -> ToolContext:
    return ToolContext(
        TenancyScope(uuid.uuid4(), org), uuid.uuid4(), datetime.now(UTC) + timedelta(seconds=60)
    )


async def keys(db: DatabaseAccess, org: uuid.UUID) -> dict[str, str]:
    async with db.transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        rows = await session.execute(sa.select(CatalogProduct.name, CatalogProduct.key))
        return {name: key for name, key in rows}


def test_a_product_edit_is_reversible_so_leo_makes_it_itself() -> None:
    assert EDIT.reversibility is Reversibility.REVERSIBLE


async def test_a_batch_of_products_changes_and_the_market_follows(db: DatabaseAccess) -> None:
    org = await seed_supplier(
        db,
        (
            row("iPhone 15", "Apple", "1000", "A-1", 5),
            row("Galaxy S24", "Samsung", "700", "B-1", 3),
        ),
    )
    found = await keys(db, org)
    tool = edit_tool(
        db.transactions,
        account_ports(),
        (ProductEdits(db.transactions, catalog_outbox()), action_items()),
    )
    changes = EditProducts(
        changes=[
            ProductChange(key=found["iPhone 15"], sale=Decimal(1500)),
            ProductChange(key=found["Galaxy S24"], stock=9),
        ]
    )

    planned = await tool.plan(changes, context(org))
    assert isinstance(planned, PlannedEffect)
    card = await tool.preview(planned, context(org))
    done = await tool.execute(planned, context(org), "action-1:0")

    assert card.params["count"] == 2
    assert "sale" in str(card.params["lines"])
    assert "stock 3 → 9" in str(card.params["lines"])
    assert done.output is not None
    assert [p.done for p in done.output.products] == [True, True]
    async with db.transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        listings = dict(
            (await session.execute(sa.select(MarketListing.name, MarketListing.sale_price))).all()
        )
        stock = await session.scalar(
            sa.select(MarketListing.stock).where(MarketListing.name == "Galaxy S24")
        )
    assert listings["iPhone 15"] == Decimal(1500)
    assert stock == 9


async def test_a_foreign_key_an_empty_change_or_a_store_is_refused(db: DatabaseAccess) -> None:
    org = await seed_supplier(db, (row("iPhone 15", "Apple", "1000", "A-1", 5),))
    _, store = await seed_store(db)
    found = await keys(db, org)
    tool = edit_tool(
        db.transactions,
        account_ports(),
        (ProductEdits(db.transactions, catalog_outbox()), action_items()),
    )

    missing = await tool.plan(
        EditProducts(changes=[ProductChange(key="nobody|phone", stock=1)]), context(org)
    )
    empty = await tool.plan(
        EditProducts(changes=[ProductChange(key=found["iPhone 15"])]), context(org)
    )
    by_store = await tool.plan(
        EditProducts(changes=[ProductChange(key=found["iPhone 15"], stock=1)]), context(store)
    )

    assert isinstance(missing, ToolError)
    assert missing.code is ToolErrorCode.NOT_FOUND
    assert isinstance(empty, ToolError)
    assert empty.code is ToolErrorCode.INVALID_ARGUMENTS
    assert isinstance(by_store, ToolError)
    assert by_store.code is ToolErrorCode.FORBIDDEN
