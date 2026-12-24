"""A store that sells the suppliers' goods on demand, over the real slices and tables."""

import uuid
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from decimal import Decimal

import sqlalchemy as sa

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.domain.places import OfferPlace, PlaceKind
from gorbusha.features.catalog.infrastructure.market_records import MarketListing
from gorbusha.features.catalog.infrastructure.records import ProductOffer
from gorbusha.features.inventory.application.assortment import AssortmentFilters
from gorbusha.features.inventory.application.supply_desk import SupplyDesk
from gorbusha.features.inventory.application.supply_needs import SupplyNeeds
from gorbusha.features.inventory.application.supply_purchases import link_order
from gorbusha.features.inventory.application.supply_switch import SupplySwitch
from gorbusha.features.inventory.domain.needs import Need
from gorbusha.features.inventory.domain.products import AssortmentItem, ManualDraft
from gorbusha.features.orders.application.bulk_orders import OrderBulk
from gorbusha.features.orders.application.context import ActorContext
from gorbusha.features.orders.contracts.events import ORDERS_EVENTS
from gorbusha.features.orders.infrastructure.records import Order, OrderItem
from gorbusha.features.sales.domain.sales import SaleStatus
from gorbusha.features.workspaces.contracts import AccountKind
from tests.features.catalog.test_market import row, seed_supplier
from tests.features.shop_bot.trade_world import Trade, open_trade
from tests.harness.database_access import DatabaseAccess

PHONE = "iPhone 18 Pro 256GB Black"
ITALY = OfferPlace(PlaceKind.COUNTRY, "IT")
JAPAN = OfferPlace(PlaceKind.COUNTRY, "JP")


@dataclass
class OnDemand:
    """One store with the broadcast, and the steps of its trade."""

    db: DatabaseAccess
    trade: Trade
    desk: SupplyDesk
    needs_reader: SupplyNeeds

    @property
    def store(self) -> uuid.UUID:
        return self.trade.store

    async def switch(self, *, on: bool) -> None:
        async with self.db.transactions.begin(TenancyScope(org_id=self.store)) as session:
            await SupplySwitch(self.trade.ports).tools_changed(
                session, self.store, {"on_demand": on}
            )

    async def goods(self) -> tuple[AssortmentItem, ...]:
        return (await self.trade.products.list(self.store, AssortmentFilters())).items

    async def only(self) -> AssortmentItem:
        items = await self.goods()
        assert len(items) == 1, [item.name for item in items]
        return items[0]

    async def needs(self) -> tuple[Need, ...]:
        return await self.needs_reader.read(self.store)

    async def add_own(self, stock: int, *, country: str = "Италия", sku: str = "MY-1") -> None:
        await self.trade.products.create_manual(
            self.store,
            ManualDraft(
                sku=sku, name="Apple iPhone 18 Pro 256Gb Black", country=country, stock=stock
            ),
        )

    async def order(self, supplier: uuid.UUID, quantity: int, status: str = "sent") -> uuid.UUID:
        """The store's order of the supplier's only product, linked as the event links it."""
        product, price = await listing_of(self.db, supplier)
        now, order_id = datetime.now(UTC), uuid.uuid4()
        async with self.db.transactions.begin(TenancyScope(org_id=self.store)) as session:
            session.add(
                Order(
                    id=order_id, number=f"ЗК-{order_id.hex[:10]}", org_id=self.store,
                    supplier_org_id=supplier, store_name="Магазин", supplier_name="Поставщик",
                    status=status, created_at=now, updated_at=now,
                )
            )  # fmt: skip
            await session.flush()
            session.add(
                OrderItem(
                    id=uuid.uuid4(), order_id=order_id, org_id=self.store,
                    supplier_org_id=supplier, product_id=product, name=PHONE, sku="SUP-1",
                    quantity=quantity, price=price, cost=price, currency="RUB", created_at=now,
                )
            )  # fmt: skip
            await session.flush()
            await link_order(session, self.trade.ports, self.store, order_id, now)
        return order_id

    async def set_status(self, order_id: uuid.UUID, status: str) -> None:
        async with self.db.transactions.begin(TenancyScope(org_id=self.store)) as session:
            await session.execute(
                sa.update(Order).where(Order.id == order_id).values(status=status)
            )

    async def forget_order(self, order_id: uuid.UUID) -> None:
        """The store removes the order from its list, through the orders slice itself."""
        actor = ActorContext(self.store, uuid.uuid4(), AccountKind.STORE)
        outbox = EventOutbox(EventTypes(ORDERS_EVENTS))
        assert await OrderBulk(self.db.transactions, self.trade.ports, outbox).delete(
            actor, (order_id,)
        )

    async def sell_paid(self, sku: str, name: str = "sale") -> None:
        await self.trade.sell(sku, 120_000, SaleStatus.PAID, name)


async def whale(
    db: DatabaseAccess,
    price: int = 100_000,
    stock: int = 10,
    *,
    place: OfferPlace | None = ITALY,
    name: str = PHONE,
) -> uuid.UUID:
    """A supplier with one listing, written as an import writes it."""
    brand = "Apple" if name.startswith("iPhone") else name.split(maxsplit=1)[0]
    line = replace(row(name, brand, str(price), f"SUP-{uuid.uuid4().hex[:4]}", stock), place=place)
    return await seed_supplier(db, (line,))


async def listing_of(db: DatabaseAccess, supplier: uuid.UUID) -> tuple[uuid.UUID, Decimal]:
    async with db.transactions.begin(TenancyScope(org_id=supplier), read_only=True) as session:
        found = (
            await session.execute(
                sa.select(MarketListing.product_id, MarketListing.sale_price).where(
                    MarketListing.org_id == supplier
                )
            )
        ).one()
    return found[0], found[1]


async def supplier_update(
    db: DatabaseAccess,
    supplier: uuid.UUID,
    *,
    stock: int | None = None,
    price: int | None = None,
    reserved: int | None = None,
) -> None:
    """The supplier's own change of its listing."""
    async with db.transactions.begin(TenancyScope(org_id=supplier)) as session:
        if stock is not None:
            await session.execute(
                sa.update(ProductOffer).where(ProductOffer.org_id == supplier).values(stock=stock)
            )
        if price is not None:
            await session.execute(
                sa.update(ProductOffer)
                .where(ProductOffer.org_id == supplier)
                .values(sale_price=price)
            )
        values = {
            name: value
            for name, value in (
                ("stock", stock),
                ("sale_price", price),
                ("reserved_stock", reserved),
            )
            if value is not None
        }
        await session.execute(
            sa.update(MarketListing).where(MarketListing.org_id == supplier).values(**values)
        )


async def open_on_demand(db: DatabaseAccess, *, percent: int | None = 10) -> OnDemand:
    """A store with the broadcast on and a general markup."""
    trade = await open_trade(db)
    world = OnDemand(
        db,
        trade,
        SupplyDesk(db.transactions, trade.ports),
        SupplyNeeds(db.transactions, trade.ports),
    )
    if percent is not None:
        await trade.percent(percent)
    await world.switch(on=True)
    return world
