"""Price, stock, order and sale writes by a key (G5.3)."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
import sqlalchemy as sa

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.market_stock import MarketStockService
from gorbusha.features.catalog.application.open_catalog import OpenCatalogService
from gorbusha.features.catalog.contracts.events import CATALOG_EVENTS
from gorbusha.features.catalog.contracts.market import MARKET_STOCK
from gorbusha.features.catalog.infrastructure.records import MarketListing
from gorbusha.features.orders.application.open_orders import OpenOrderService
from gorbusha.features.orders.contracts.events import ORDERS_EVENTS
from gorbusha.features.orders.contracts.open import (
    OpenOrderChange,
    OpenOrderDraft,
    OpenOrderFilter,
    OpenOrderLine,
)
from gorbusha.features.sales.application.open_sales import OpenSaleService
from gorbusha.features.sales.contracts.events import SALES_EVENTS
from gorbusha.features.sales.domain.sales import (
    SaleChannel,
    SaleDraft,
    SaleLine,
    SaleStatus,
)
from gorbusha.features.workspaces.contracts import ACCOUNT_READER
from gorbusha.features.workspaces.contracts.batches import ACCOUNT_AVATAR_URLS, PUBLIC_ACCOUNTS
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from tests.features.catalog.test_market import row, seed_supplier
from tests.features.orders.fakes import NoAvatars
from tests.features.orders.test_send import seed as seed_orders
from tests.harness.connections import fetch_rows, fetch_value
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def test_price_and_stock_writes_rebuild_the_listing_and_emit_events(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    supplier = await seed_supplier(homes, (row("Apple iPhone 15", "Apple", "74990", "APL-15", 12),))
    outbox = EventOutbox(EventTypes(CATALOG_EVENTS))
    catalog = OpenCatalogService(homes.transactions, outbox)

    price = await catalog.set_price(Home.RU, supplier, "APL-15", Decimal("70000"))
    stock = await catalog.set_stock(Home.RU, supplier, "APL-15", 3)
    async with homes.transactions.begin(
        TenancyScope(Home.RU, org_id=supplier), read_only=True
    ) as session:
        listing = await session.scalar(
            sa.select(MarketListing).where(MarketListing.sku == "APL-15")
        )
    events = await fetch_rows(
        run_slot.claimed.connections[Home.RU],
        "SELECT event_type FROM outbox_messages WHERE event_type IN (%s, %s) ORDER BY event_type",
        ("catalog.price.changed", "catalog.stock.changed"),
    )

    assert price.price == Decimal("70000")
    assert stock.stock == 3
    assert listing is not None
    assert [item["event_type"] for item in events] == [
        "catalog.price.changed",
        "catalog.stock.changed",
    ]


async def test_an_open_order_is_created_and_moved(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    store, user, offers = await seed_orders(homes)
    supplier, product = offers[0]
    ports = PortDirectory()
    ports.install(
        [
            ACCOUNT_READER.bind(AccountDirectory()),
            PUBLIC_ACCOUNTS.bind(AccountDirectory()),
            ACCOUNT_AVATAR_URLS.bind(NoAvatars()),
            MARKET_STOCK.bind(MarketStockService(homes.transactions, ports)),
        ]
    )
    outbox = EventOutbox(EventTypes(ORDERS_EVENTS))
    service = OpenOrderService(homes.transactions, ports, outbox)

    order = await service.create(
        Home.RU,
        store,
        OpenOrderDraft(user, supplier, (OpenOrderLine(product, 2),), "Из API"),
    )
    moved = await service.transition(
        Home.RU, supplier, "supplier", user, OpenOrderChange(order.id, "processing")
    )

    assert (order.number.startswith("ЗК-"), order.total) == (True, Decimal("2400"))
    assert (moved.status, moved.id) == ("processing", order.id)
    events = await fetch_rows(
        run_slot.claimed.connections[Home.RU],
        "SELECT event_type FROM outbox_messages WHERE event_type = %s",
        ("orders.order.created",),
    )
    assert len(events) == 1


async def test_a_retried_open_order_is_one_order(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    store, user, offers = await seed_orders(homes)
    supplier, product = offers[0]
    ports = PortDirectory()
    ports.install(
        [
            ACCOUNT_READER.bind(AccountDirectory()),
            PUBLIC_ACCOUNTS.bind(AccountDirectory()),
            ACCOUNT_AVATAR_URLS.bind(NoAvatars()),
            MARKET_STOCK.bind(MarketStockService(homes.transactions, ports)),
        ]
    )
    outbox = EventOutbox(EventTypes(ORDERS_EVENTS))
    service = OpenOrderService(homes.transactions, ports, outbox)
    key, print_ = "open-order-1", "a" * 64

    first = await service.create(
        Home.RU,
        store,
        OpenOrderDraft(
            user, supplier, (OpenOrderLine(product, 2),), "Из API", "courier", key, print_
        ),
    )
    second = await service.create(
        Home.RU,
        store,
        OpenOrderDraft(
            user, supplier, (OpenOrderLine(product, 2),), "Из API", "courier", key, print_
        ),
    )
    with pytest.raises(AppError) as reused:
        await service.create(
            Home.RU,
            store,
            OpenOrderDraft(
                user, supplier, (OpenOrderLine(product, 3),), "Другой", "courier", key, "b" * 64
            ),
        )

    assert first.id == second.id
    assert (
        await fetch_value(
            run_slot.claimed.connections[Home.RU],
            "SELECT count(*) FROM orders WHERE org_id = %s",
            (store,),
        )
        == 1
    )
    assert reused.value.code == "idempotency_key_reused"


async def test_an_invalid_cursor_is_a_422(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    store = uuid.uuid4()
    orders = OpenOrderService(homes.transactions)
    sales = OpenSaleService(homes.transactions)

    with pytest.raises(AppError) as bad_order:
        await orders.list(Home.RU, store, "store", OpenOrderFilter(cursor="@@@"))
    with pytest.raises(AppError) as bad_sale:
        await sales.list(Home.RU, store, cursor="@@@")

    assert bad_order.value.code == "invalid_cursor"
    assert bad_sale.value.code == "invalid_cursor"


async def test_a_sale_recorded_twice_is_one_sale(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    store = uuid.uuid4()
    outbox = EventOutbox(
        __import__("gorbusha.core.events.catalog", fromlist=["EventTypes"]).EventTypes(SALES_EVENTS)
    )
    service = OpenSaleService(homes.transactions, outbox)
    draft = SaleDraft(
        external_id="ext-open-1",
        channel=SaleChannel.API,
        status=SaleStatus.PAID,
        customer="Анна",
        lines=(SaleLine("A-1", "Phone", 1, Decimal("1000"), Decimal("700")),),
        occurred_at=datetime.now(UTC),
    )

    first = await service.record(Home.RU, store, draft, "open-sale-1")
    second = await service.record(Home.RU, store, draft, "open-sale-1")
    events = await fetch_rows(
        run_slot.claimed.connections[Home.RU],
        "SELECT event_type FROM outbox_messages WHERE event_type = %s",
        ("sales.sale.recorded",),
    )

    assert first.id == second.id
    assert (first.total, second.total) == (Decimal("1000"), Decimal("1000"))
    assert len(events) == 1
