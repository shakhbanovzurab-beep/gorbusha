"""What runs out and what does not sell is counted by the server, never by the model.

The pace comes from paid sales of the last 30 business days, whatever the case of a sale's SKU;
sold-out goods that still sold come first, goods without a sale are not "running out", and
another store's sales change nothing.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from gorbusha.core.agent_tools.results import ToolErrorCode
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.inventory.channels.agent_goods_specs import Goods, ListGoods
from gorbusha.features.inventory.channels.agent_specs import AddGoods, NewItem
from gorbusha.features.inventory.domain.pace import PACE_DAYS, Selling, paced, running_out, unsold
from gorbusha.features.inventory.domain.products import AssortmentItem
from gorbusha.features.sales.infrastructure.records import Sale, SaleItem
from tests.doubles.business_calendar import MOSCOW
from tests.features.inventory.test_agent_tools import Tools, context
from tests.features.inventory.test_products import products, seed
from tests.harness.database_access import DatabaseAccess

TODAY = date(2026, 12, 23)


@dataclass(frozen=True, slots=True)
class Sold:
    """One sale line to seed: a SKU, its units, how many days ago and in what status."""

    sku: str
    units: int
    days_ago: int
    status: str = "paid"


async def sell(db: DatabaseAccess, store: uuid.UUID, *lines: Sold) -> None:
    now = datetime.now(UTC)
    async with db.transactions.begin(TenancyScope(org_id=store)) as session:
        for line in lines:
            sale = Sale(
                id=uuid.uuid4(), org_id=store, number=f"S-{uuid.uuid4().hex[:8]}", channel="site",
                status=line.status, customer="", total=Decimal(100) * line.units,
                cost=Decimal(50) * line.units, margin=Decimal(50) * line.units,
                occurred_at=now - timedelta(days=line.days_ago), created_at=now, updated_at=now,
            )  # fmt: skip
            session.add(sale)
            await session.flush()
            session.add(
                SaleItem(
                    id=uuid.uuid4(),
                    sale_id=sale.id,
                    org_id=store,
                    sku=line.sku,
                    name=line.sku,
                    quantity=line.units,
                    price=Decimal(100),
                    cost=Decimal(50),
                    created_at=now,
                )
            )


def good(sku: str, stock: int) -> AssortmentItem:
    return AssortmentItem(
        id=uuid.uuid4(), product_id=None, sku=sku, name=sku, supplier_name="",
        purchase_price=None, retail_price=None, purchased=0, sold=0, stock_adjustment=0,
        stock=stock, source="manual", updated_at=None,
    )  # fmt: skip


@given(
    st.lists(st.tuples(st.integers(0, 500), st.integers(0, 300)), max_size=12), st.integers(0, 90)
)
def test_every_good_that_runs_out_in_time_is_listed_soonest_first(
    goods: list[tuple[int, int]], within: int
) -> None:
    items = [good(f"G{index}", stock) for index, (stock, _) in enumerate(goods)]
    selling = {f"g{i}": Selling(recent, TODAY) for i, (_, recent) in enumerate(goods)}

    found = running_out(paced(items, selling), within)

    # Запас на N полных дней: столько же дней в том же темпе товара хватает, на день больше — нет.
    for item in found:
        assert item.days_left is not None
        assert item.days_left * item.recent <= item.item.stock * PACE_DAYS
        assert (item.days_left + 1) * item.recent > item.item.stock * PACE_DAYS
    left = [item.days_left or 0 for item in found]
    assert left == sorted(left)
    expected = {
        f"G{i}" for i, (stock, recent) in enumerate(goods)
        if recent and stock * PACE_DAYS // recent <= within
    }  # fmt: skip
    assert {item.item.sku for item in found} == expected


def test_goods_on_hand_without_a_sale_come_longest_unsold_first() -> None:
    items = [good("fresh", 3), good("old", 2), good("never", 1), good("gone", 0)]
    selling = {
        "fresh": Selling(4, TODAY),
        "old": Selling(0, TODAY - timedelta(days=80)),
        "gone": Selling(0, TODAY - timedelta(days=90)),
    }

    found = unsold(paced(items, selling), TODAY - timedelta(days=59))

    assert [item.item.sku for item in found] == ["never", "old"]


async def test_leo_reads_what_runs_out_and_what_does_not_sell(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)
    tools, call = Tools(db), context(user, store)
    items = [
        NewItem(sku=sku, name=sku, stock=stock, purchase_price=Decimal(10))
        for sku, stock in (("FAST", 32), ("GONE", 6), ("SLOW", 90), ("DEAD", 7), ("OLD", 9))
    ]
    await tools.apply("inventory.add", AddGoods(items=items), call, "pace:0")
    await sell(
        db, store, Sold("FAST", 20, 1), Sold("fast ", 10, 2), Sold("GONE", 6, 3),
        Sold("SLOW", 3, 4), Sold("OLD", 4, 70), Sold("DEAD", 5, 1, "refunded"),
    )  # fmt: skip
    await sell(db, uuid.uuid4(), Sold("DEAD", 6, 1), Sold("OLD", 9, 1))
    read = tools.read("inventory.products").run

    ending = (await read(ListGoods(runs_out_days=14), call)).output
    silent = (await read(ListGoods(unsold_days=60, query=""), call)).output
    first = (await read(ListGoods(unsold_days=60, limit=1), call)).output
    assert isinstance(ending, Goods)
    assert isinstance(silent, Goods)
    assert isinstance(first, Goods)
    second = (await read(ListGoods(unsold_days=60, limit=1, cursor=first.next_cursor), call)).output
    stale = await read(ListGoods(unsold_days=60, cursor="gone"), call)

    rows = [(row.sku, row.stock, row.pace) for row in ending.goods]
    assert [
        (sku, stock, pace.sold_30_days, pace.days_left) for sku, stock, pace in rows if pace
    ] == [
        ("GONE", 0, 6, 0),
        ("FAST", 2, 30, 2),
    ]
    assert [(row.sku, row.stock) for row in silent.goods] == [("DEAD", 7), ("OLD", 5)]
    assert (silent.total, silent.units, silent.purchase_value) == (2, 12, Decimal(120))
    today = MOSCOW.date_of(datetime.now(UTC))
    assert silent.windows is not None
    assert silent.windows.startswith(f"no paid sale {today - timedelta(days=59)} to {today}; ")
    assert [row.sku for row in first.goods] == ["DEAD"]
    assert second is not None
    assert ([row.sku for row in second.goods], second.next_cursor) == (["OLD"], None)
    assert stale.error is not None
    assert stale.error.code is ToolErrorCode.INVALID_ARGUMENTS


async def test_sales_of_one_sku_in_two_cases_leave_the_stock_together(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)
    tools, call = Tools(db), context(user, store)
    items = [NewItem(sku="Ab-9", name="Case", stock=10)]
    await tools.apply("inventory.add", AddGoods(items=items), call, "case:0")

    await sell(db, store, Sold("AB-9", 3, 1), Sold("ab-9", 4, 2))

    goods = {item.sku: item for item in await products(db).assortment(store)}
    assert (goods["Ab-9"].sold, goods["Ab-9"].stock) == (7, 3)
