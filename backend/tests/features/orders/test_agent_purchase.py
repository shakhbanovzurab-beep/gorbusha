"""Leo buys for a store at the lowest total, and only at the prices it showed (ADR 0098 LO-D7).

Two suppliers list the same phone (spelt differently) and the same laptop at different prices
and stock; one also lists the phone in another colour. The plan splits the purchase where that
is cheaper, never mixes colours, asks to choose when the words fit several products, and the
purchase places one order per supplier — or refuses, leaving nothing behind, when a price moved,
the store's draft holds other lines, or a supplier's minimum is not met.
"""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import sqlalchemy as sa

from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.events import ActionItemExecuted
from gorbusha.core.agent_tools.results import PlannedEffect, ToolError, ToolErrorCode
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.market_offer_search import MarketOfferSearch
from gorbusha.features.catalog.application.market_stock import MarketStockService
from gorbusha.features.catalog.channels.agent_compare import CompareArgs, compare_tool
from gorbusha.features.catalog.contracts.market import MARKET_STOCK
from gorbusha.features.catalog.contracts.market_offers import MARKET_OFFERS
from gorbusha.features.catalog.domain.imports import ParsedRow
from gorbusha.features.catalog.domain.places import OfferPlace, PlaceKind
from gorbusha.features.catalog.infrastructure.market_records import MarketListing
from gorbusha.features.orders.application.drafts import AddLine, Drafts
from gorbusha.features.orders.channels.agent_purchase import purchase_tools
from gorbusha.features.orders.channels.agent_purchase_specs import (
    PlanPurchase,
    Purchase,
    PurchaseLine,
    WantedItem,
)
from gorbusha.features.orders.contracts.events import ORDERS_EVENTS
from gorbusha.features.orders.infrastructure.records import Order
from gorbusha.features.workspaces.contracts import ACCOUNT_READER
from gorbusha.features.workspaces.contracts.batches import ACCOUNT_AVATAR_URLS, PUBLIC_ACCOUNTS
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from gorbusha.features.workspaces.infrastructure.organization_records import SupplierProfile
from tests.features.catalog.catalog_seats import action_items
from tests.features.catalog.test_market import seed_store, seed_supplier
from tests.features.orders.fakes import NoAvatars
from tests.harness.database_access import DatabaseAccess

PHONE = "Apple iPhone 18 256GB Black"
LAPTOP = "MacBook Air M4 16/512 Silver"


def line(name: str, price: str, stock: int, country: str) -> ParsedRow:
    return ParsedRow(
        row=2, name=name, brand="Apple", sku=f"{name[:12]}-{country}", price=Decimal(price),
        stock=stock, currency="RUB", storage=None,
        place=OfferPlace(PlaceKind.COUNTRY, code=country),
    )  # fmt: skip


def ports(db: DatabaseAccess) -> PortDirectory:
    directory = PortDirectory()
    directory.install(
        [
            ACCOUNT_READER.bind(AccountDirectory()),
            PUBLIC_ACCOUNTS.bind(AccountDirectory()),
            ACCOUNT_AVATAR_URLS.bind(NoAvatars()),
            MARKET_STOCK.bind(MarketStockService(db.transactions, directory)),
            MARKET_OFFERS.bind(MarketOfferSearch(db.transactions)),
        ]
    )
    return directory


class Market:
    """Two suppliers and a store, with the store's Leo tools."""

    def __init__(self, db: DatabaseAccess, first: uuid.UUID, second: uuid.UUID) -> None:
        self.db, self.first, self.second = db, first, second
        self.ports = ports(db)
        items = action_items()
        outbox = EventOutbox(EventTypes([*ORDERS_EVENTS, ActionItemExecuted]))
        self.plan, self.purchase = purchase_tools(db.transactions, self.ports, outbox, items)

    async def store(self) -> ToolContext:
        user, org = await seed_store(self.db)
        return ToolContext(
            TenancyScope(user, org), uuid.uuid4(), datetime.now(UTC) + timedelta(seconds=40)
        )


async def market(db: DatabaseAccess) -> Market:
    first = await seed_supplier(db, (line(PHONE, "1000", 6, "JP"), line(LAPTOP, "1500", 5, "US")))
    second = await seed_supplier(
        db,
        (
            line("iPhone 18 256Gb Black", "1050", 20, "JP"),
            line("iPhone 18 256GB White", "990", 9, "JP"),
            line("Apple MacBook Air M4 16/512 Silver", "1400", 2, "US"),
        ),
    )
    return Market(db, first, second)


WANTED = PlanPurchase(
    items=[
        WantedItem(query="iPhone 18 256GB Black", quantity=10, country="jp"),
        WantedItem(query="MacBook Air M4 16/512", quantity=3),
    ]
)


async def test_the_same_product_is_compared_across_suppliers_and_colours_stay_apart(
    db: DatabaseAccess,
) -> None:
    bench = await market(db)
    compare = compare_tool(db.transactions, bench.ports)

    result = await compare.run(CompareArgs(query="iPhone 18 256GB"), await bench.store())

    assert result.output is not None
    black, white = result.output.products
    assert (black.suppliers, black.best_price, black.spread) == (2, Decimal(1000), Decimal(50))
    assert (white.suppliers, white.best_price) == (1, Decimal(990))


async def test_the_plan_splits_lines_where_that_is_cheaper(db: DatabaseAccess) -> None:
    bench = await market(db)

    result = await bench.plan.run(WANTED, await bench.store())

    assert result.output is not None
    plan = result.output
    bought = sorted(
        (str(each.supplier_id), each.name, each.quantity, each.price) for each in plan.lines
    )
    assert sorted((s, q, p) for s, _, q, p in bought) == sorted(
        [
            (str(bench.first), 6, Decimal(1000)), (str(bench.second), 4, Decimal(1050)),
            (str(bench.second), 2, Decimal(1400)), (str(bench.first), 1, Decimal(1500)),
        ]
    )  # fmt: skip
    assert plan.total == Decimal(14500)
    assert [item.status for item in plan.items] == ["planned", "planned"]
    assert plan.exact
    assert plan.single_supplier_total is None


async def test_words_that_fit_several_products_ask_to_choose_and_a_choice_is_planned(
    db: DatabaseAccess,
) -> None:
    bench = await market(db)
    store = await bench.store()

    vague = await bench.plan.run(
        PlanPurchase(items=[WantedItem(query="iPhone 18 256GB", quantity=2)]), store
    )
    assert vague.output is not None
    (item,) = vague.output.items
    white = next(variant for variant in item.variants if variant.color == "white")
    chosen = await bench.plan.run(
        PlanPurchase(
            items=[WantedItem(query="iPhone 18 256GB", quantity=2, product=white.product)]
        ),
        store,
    )

    assert (item.status, len(item.variants), vague.output.lines) == ("choose", 2, [])
    assert chosen.output is not None
    assert chosen.output.total == Decimal(1980)


async def test_a_purchase_places_one_order_per_supplier_at_the_prices_shown(
    db: DatabaseAccess,
) -> None:
    bench = await market(db)
    store = await bench.store()
    plan = (await bench.plan.run(WANTED, store)).output
    assert plan is not None
    lines = Purchase(
        lines=[
            PurchaseLine(
                supplier_id=each.supplier_id,
                product_id=each.product_id,
                quantity=each.quantity,
                price=each.price,
            )
            for each in plan.lines
        ]
    )

    planned = await bench.purchase.plan(lines, store)
    assert isinstance(planned, PlannedEffect)
    card = await bench.purchase.preview(planned, store)
    done = await bench.purchase.execute(planned, store, "action-1:0")
    again = await bench.purchase.execute(planned, store, "action-1:0")

    assert (card.params["orders"], card.params["units"]) == (2, 13)
    assert str(card.params["total"]).startswith("14 500.00")
    assert "6 × Apple iPhone 18 256GB Black" in str(card.params["lines"])
    assert done.output is not None
    assert len(done.output.orders) == 2
    assert done.output.total == Decimal(14500)
    assert again.output == done.output
    async with db.transactions.begin(store.scope, read_only=True) as session:
        assert await session.scalar(sa.select(sa.func.count()).select_from(Order)) == 2
    org = store.scope.org_id
    assert org is not None
    assert all(not draft.items for draft in await Drafts(db.transactions, bench.ports).list(org))


async def test_a_moved_price_or_a_busy_draft_refuses_and_leaves_nothing(db: DatabaseAccess) -> None:
    bench = await market(db)
    store = await bench.store()
    plan = (await bench.plan.run(WANTED, store)).output
    assert plan is not None
    lines = Purchase(
        lines=[
            PurchaseLine(
                supplier_id=each.supplier_id,
                product_id=each.product_id,
                quantity=each.quantity,
                price=each.price,
            )
            for each in plan.lines
        ]
    )
    planned = await bench.purchase.plan(lines, store)
    assert isinstance(planned, PlannedEffect)
    async with db.transactions.begin(TenancyScope(org_id=bench.second)) as session:
        await session.execute(sa.update(MarketListing).values(sale_price=Decimal(1100)))

    moved = await bench.purchase.execute(planned, store, "action-2:0")
    refused = await bench.purchase.plan(lines, store)
    org = store.scope.org_id
    assert org is not None
    drafts = Drafts(db.transactions, bench.ports)
    draft = await drafts.create(org, store.scope.user_id or uuid.uuid4())
    first_line = plan.lines[0]
    await drafts.add_items(
        org, draft.id, [AddLine(first_line.supplier_id, first_line.product_id, 1)]
    )
    single = PurchaseLine(
        supplier_id=first_line.supplier_id,
        product_id=first_line.product_id,
        quantity=1,
        price=first_line.price,
    )
    busy = await bench.purchase.plan(Purchase(lines=[single]), store)

    assert moved.error is not None
    assert moved.error.code is ToolErrorCode.CONFLICT
    assert isinstance(refused, ToolError)
    assert refused.code is ToolErrorCode.CONFLICT
    assert isinstance(busy, ToolError)
    assert busy.code is ToolErrorCode.CONFLICT
    async with db.transactions.begin(store.scope, read_only=True) as session:
        assert await session.scalar(sa.select(sa.func.count()).select_from(Order)) == 0


async def test_a_supplier_whose_minimum_is_not_reached_is_left_out(db: DatabaseAccess) -> None:
    bench = await market(db)
    async with db.transactions.begin(TenancyScope(org_id=bench.second)) as session:
        session.add(SupplierProfile(org_id=bench.second, min_order=100_000))
        phone = await session.scalar(
            sa.select(MarketListing.product_id).where(MarketListing.name.like("%Black%"))
        )
    assert phone is not None
    store = await bench.store()

    plan = (await bench.plan.run(WANTED, store)).output
    one = PurchaseLine(supplier_id=bench.second, product_id=phone, quantity=1, price=Decimal(1050))
    below = await bench.purchase.plan(Purchase(lines=[one]), store)

    assert plan is not None
    assert {item.supplier_id for item in plan.lines} == {bench.first}
    assert [item.status for item in plan.items] == ["short", "planned"]
    assert isinstance(below, ToolError)
    assert below.code is ToolErrorCode.INVALID_ARGUMENTS
