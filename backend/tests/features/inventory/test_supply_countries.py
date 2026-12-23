"""One supplier's product from two countries is two goods, from the showcase to delivery."""

import uuid
from dataclasses import replace
from decimal import Decimal

import sqlalchemy as sa

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.application.market_supply import MarketSupplyReader
from gorbusha.features.catalog.infrastructure.market_records import MarketListing
from gorbusha.features.catalog.infrastructure.records import ProductOffer
from gorbusha.features.inventory.application.supply_purchases import link_order
from gorbusha.features.orders.application.context import ActorContext
from gorbusha.features.orders.application.drafts import AddLine
from gorbusha.features.orders.domain.orders import OrderStatus
from gorbusha.features.workspaces.contracts import AccountKind
from tests.features.catalog.test_market import row, seed_supplier
from tests.features.orders.test_send import services
from tests.features.shop_bot.supply_world import (
    ITALY,
    JAPAN,
    PHONE,
    OnDemand,
    listing_of,
    open_on_demand,
)
from tests.harness.database_access import DatabaseAccess


async def two_countries(db: DatabaseAccess) -> uuid.UUID:
    """Five units from Italy at 100 000 and three from Japan at 90 000 under one SKU."""
    lines = tuple(
        replace(row(PHONE, "Apple", str(price), "SUP-1", stock), place=place)
        for price, stock, place in ((100_000, 5, ITALY), (90_000, 3, JAPAN))
    )
    return await seed_supplier(db, lines)


async def stocks(world: OnDemand) -> dict[str, tuple[int, Decimal | None]]:
    return {item.country: (item.stock, item.purchase_price) for item in await world.goods()}


async def test_the_ordered_country_is_bought_reserved_and_delivered(db: DatabaseAccess) -> None:
    supplier = await two_countries(db)
    world = await open_on_demand(db)
    japan, italy = Decimal(90_000), Decimal(100_000)
    assert await stocks(world) == {"IT": (5, italy), "JP": (3, japan)}

    sku = next(item.sku for item in await world.goods() if item.country == "IT")
    await world.sell_paid(sku)
    assert await stocks(world) == {"IT": (4, italy), "JP": (3, japan)}
    (need,) = await world.needs()
    (line,) = need.lines
    assert (need.country, line.country, line.price) == ("IT", "IT", italy)

    ports = world.trade.ports
    drafts, sender, orders = services(db)
    user = uuid.uuid4()
    draft = await drafts.create(world.store, user)
    product, _ = await listing_of(db, supplier)
    draft = await drafts.add_items(
        world.store,
        draft.id,
        (AddLine(supplier, product, 2, "IT"), AddLine(supplier, product, 1)),
    )
    assert [(item.country, item.price) for item in draft.items] == [("IT", italy), (None, japan)]
    assert await world.needs() == ()

    (order,) = await sender.send(world.store, user, draft.id)
    async with db.transactions.begin(TenancyScope(org_id=world.store)) as session:
        await link_order(session, ports, world.store, order.id, order.created_at)
    # Две итальянские и одна японская в резерве; проданная итальянская приедет с заказом.
    assert await stocks(world) == {"IT": (3, italy), "JP": (2, japan)}

    seller = ActorContext(supplier, uuid.uuid4(), AccountKind.SUPPLIER)
    for status in (OrderStatus.PROCESSING, OrderStatus.PACKED, OrderStatus.SHIPPED):
        await orders.transition(seller, order.id, status)
    await orders.transition(
        ActorContext(world.store, user, AccountKind.STORE), order.id, OrderStatus.DELIVERED
    )
    async with db.transactions.begin(TenancyScope(org_id=supplier), read_only=True) as session:
        offers = await session.execute(
            sa.select(ProductOffer.place_code, ProductOffer.stock).where(
                ProductOffer.org_id == supplier
            )
        )
        left = {code: stock for code, stock in offers}
        listing = await session.scalar(
            sa.select(MarketListing).where(MarketListing.org_id == supplier)
        )
    assert left == {"IT": 3, "JP": 2}
    assert listing is not None
    assert (listing.stock, listing.reserved_stock, listing.reserved_countries) == (5, 0, {})
    # Своя итальянская (2 куплено, 1 продана) и три у поставщика; своя японская и две.
    assert {country: stock for country, (stock, _) in (await stocks(world)).items()} == {
        "IT": 4,
        "JP": 3,
    }


async def test_the_listings_of_one_product_are_those_of_the_whole_market(
    db: DatabaseAccess,
) -> None:
    supplier = await two_countries(db)
    await seed_supplier(db, (row("Galaxy S26 256GB Black", "Samsung", "80000", "SUP-9", 4),))
    product, _ = await listing_of(db, supplier)
    reader = MarketSupplyReader()

    async with db.transactions.begin(TenancyScope(), read_only=True) as session:
        market = (await reader.goods(session)).by_product
        found = await reader.listings_of(session, {product})

    assert len(found) == 3
    assert found == {key: item for key, item in market.items() if item.product_id == product}
    assert len(market) > len(found)
