"""The store sales table, filters and totals (G3.2)."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.sales.application.reads import SalesQuery, SalesReads
from gorbusha.features.sales.infrastructure.records import Sale, SaleItem
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

NOW = datetime.now(UTC)


async def seed(homes: DatabaseAccess) -> tuple[uuid.UUID, uuid.UUID]:
    user, org = uuid.uuid4(), uuid.uuid4()
    rows = [
        ("ПР-00001", "site", "paid", "Анна", NOW - timedelta(days=1), "1000", "700", "Phone"),
        ("ПР-00002", "telegram", "paid", "Иван", NOW - timedelta(days=2), "500", "200", "Case"),
        ("ПР-00003", "site", "pending", "Пётр", NOW - timedelta(days=3), "200", "100", "Cable"),
        ("ПР-00004", "site", "paid", "Старый", NOW - timedelta(days=40), "900", "800", "Old"),
    ]
    async with homes.transactions.begin(TenancyScope(Home.RU, user, org)) as session:
        for number, channel, status, customer, at, total, cost, name in rows:
            sale_id = uuid.uuid4()
            session.add(
                Sale(
                    id=sale_id,
                    org_id=org,
                    number=number,
                    channel=channel,
                    status=status,
                    customer=customer,
                    total=Decimal(total),
                    cost=Decimal(cost),
                    margin=Decimal(total) - Decimal(cost),
                    occurred_at=at,
                    created_at=at,
                    updated_at=at,
                    bot_username="shop_bot" if channel == "telegram" else None,
                )
            )
            await session.flush()
            session.add(
                SaleItem(
                    id=uuid.uuid4(),
                    sale_id=sale_id,
                    org_id=org,
                    sku=f"SKU-{number}",
                    name=name,
                    quantity=1,
                    price=Decimal(total),
                    cost=Decimal(cost),
                    created_at=at,
                )
            )
    return user, org


async def test_totals_count_only_paid_sales(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    _, org = await seed(homes)
    page = await SalesReads(homes.transactions).page(Home.RU, org, SalesQuery(period=30))

    assert page.totals.paid_count == 2
    assert page.totals.revenue == Decimal("1500")
    assert page.totals.margin == Decimal("600")
    assert page.totals.average == Decimal("750")
    assert page.totals.pending_count == 1
    assert page.totals.telegram_count == 1
    assert page.totals.telegram_revenue == Decimal("500")
    assert round(page.totals.telegram_share, 4) == 0.3333


async def test_channel_search_and_period_narrow_the_page(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    _, org = await seed(homes)
    reads = SalesReads(homes.transactions)

    site = await reads.page(Home.RU, org, SalesQuery(period=30, channel="site"))
    found = await reads.page(Home.RU, org, SalesQuery(period=30, query="Case"))
    old = await reads.page(Home.RU, org, SalesQuery(period=7))

    assert {sale.number for sale in site.items} == {"ПР-00001", "ПР-00003"}
    assert [sale.number for sale in found.items] == ["ПР-00002"]
    assert {sale.number for sale in old.items} == {"ПР-00001", "ПР-00002", "ПР-00003"}


async def test_the_cursor_pages_without_repeating(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    _, org = await seed(homes)
    reads = SalesReads(homes.transactions)

    first = await reads.page(Home.RU, org, SalesQuery(period=30, limit=2))
    second = await reads.page(
        Home.RU, org, SalesQuery(period=30, limit=2, cursor=first.next_cursor)
    )

    assert len(first.items) == 2
    assert first.next_cursor is not None
    assert {sale.id for sale in first.items}.isdisjoint({sale.id for sale in second.items})
    assert len(second.items) == 1
    assert second.next_cursor is None


async def test_another_store_sees_nothing(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    await seed(homes)
    other = await SalesReads(homes.transactions).page(Home.RU, uuid.uuid4(), SalesQuery())
    assert other.items == ()
    assert other.totals.revenue == Decimal("0")
