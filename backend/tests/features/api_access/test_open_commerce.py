"""Open orders and sales read their side's rows (G5.2)."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.orders.application.open_orders import OpenOrderService
from gorbusha.features.orders.contracts.open import OpenOrderFilter
from gorbusha.features.orders.infrastructure.records import Order, OrderItem
from gorbusha.features.sales.application.open_sales import OpenSaleService
from gorbusha.features.sales.infrastructure.records import Sale, SaleItem
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def test_orders_are_listed_for_each_side_and_stores_summarised(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    store, supplier, user = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    now = datetime.now(UTC)
    async with homes.transactions.begin(TenancyScope(Home.RU, user, store)) as session:
        order = Order(
            id=uuid.uuid4(),
            number="ЗК-00001",
            org_id=store,
            supplier_org_id=supplier,
            store_name="Техномир",
            store_city="Москва",
            supplier_name="Поставщик",
            status="sent",
            created_at=now,
        )
        session.add(order)
        await session.flush()
        session.add(
            OrderItem(
                id=uuid.uuid4(),
                order_id=order.id,
                org_id=store,
                supplier_org_id=supplier,
                product_id=uuid.uuid4(),
                name="Phone",
                quantity=2,
                price=Decimal("1000"),
            )
        )
    service = OpenOrderService(homes.transactions)

    store_page = await service.list(Home.RU, store, "store", OpenOrderFilter())
    supplier_page = await service.list(Home.RU, supplier, "supplier", OpenOrderFilter())
    stores, _ = await service.stores(Home.RU, supplier)

    assert [item.number for item in store_page.items] == ["ЗК-00001"]
    assert store_page.items[0].total == Decimal("2000")
    assert supplier_page.items[0].store_id == store
    assert (stores[0].orders_30d, stores[0].total_30d) == (1, Decimal("2000"))


async def test_sales_are_listed_since_and_page(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    store, user = uuid.uuid4(), uuid.uuid4()
    now = datetime.now(UTC)
    async with homes.transactions.begin(TenancyScope(Home.RU, user, store)) as session:
        for index in range(3):
            sale_id = uuid.uuid4()
            at = now - timedelta(days=index)
            session.add(
                Sale(
                    id=sale_id,
                    org_id=store,
                    number=f"ПР-{index + 1:05d}",
                    channel="site",
                    status="paid",
                    total=Decimal("1000"),
                    cost=Decimal("700"),
                    margin=Decimal("300"),
                    occurred_at=at,
                    created_at=at,
                    updated_at=at,
                )
            )
            await session.flush()
            session.add(
                SaleItem(
                    id=uuid.uuid4(),
                    sale_id=sale_id,
                    org_id=store,
                    name="Phone",
                    quantity=1,
                    price=Decimal("1000"),
                    cost=Decimal("700"),
                )
            )
    service = OpenSaleService(homes.transactions)

    first = await service.list(Home.RU, store, limit=2)
    second = await service.list(Home.RU, store, limit=2, cursor=first.next_cursor)
    recent = await service.list(Home.RU, store, since=now - timedelta(days=1))

    assert [item.number for item in first.items] == ["ПР-00001", "ПР-00002"]
    assert second.items[0].number == "ПР-00003"
    assert [item.number for item in recent.items] == ["ПР-00001", "ПР-00002"]
