"""A deleted sale is gone for good: no price change or price list brings it back."""

import uuid
from decimal import Decimal

import pytest

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.sales.contracts import SaleStatus
from tests.features.shop_bot.trade_world import Trade, open_trade
from tests.harness.connections import fetch_value
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

LEFTOVERS = {
    "sales": "SELECT count(*) FROM sales WHERE org_id = %s",
    "sale_items": "SELECT count(*) FROM sale_items WHERE org_id = %s",
    "shop_orders": "SELECT count(*) FROM shop_orders WHERE account_id = %s",
    "shop_order_items": "SELECT count(*) FROM shop_order_items WHERE account_id = %s",
}


async def rows(run_slot: RunSlot, store: uuid.UUID) -> dict[str, object]:
    """How many rows of sales and requests the store has, table by table."""
    connection = run_slot.claimed.connection
    return {
        table: await fetch_value(connection, query, (str(store),))
        for table, query in LEFTOVERS.items()
    }


async def move_prices(trade: Trade) -> None:
    """Everything that used to write a deleted sale again."""
    await trade.percent(25)
    await trade.load("Phone,A-1,2000,5\nCase,B-2,200,5")
    await trade.load("Phone,A-1,3000,5\nCase,B-2,300,5")
    await trade.percent(5)


async def test_a_deleted_sale_does_not_return_after_markups_and_price_lists(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    trade = await open_trade(db)
    await trade.load("Phone,A-1,1000,5")
    await trade.percent(10)
    order = await trade.request("A-1")
    (sale,) = await trade.sales()

    await trade.manage.delete(trade.store, sale.id)
    assert set((await rows(run_slot, trade.store)).values()) == {0}

    await move_prices(trade)

    assert set((await rows(run_slot, trade.store)).values()) == {0}
    with pytest.raises(AppError) as gone:
        await trade.orders.change_status(trade.store, order.id, "confirmed")
    assert gone.value.code == "shop_order_not_found"
    with pytest.raises(AppError) as again:
        await trade.manage.delete(trade.store, sale.id)
    assert again.value.code == "sale_not_found"


async def test_a_bulk_deletion_is_final_and_leaves_the_other_sales(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    trade = await open_trade(db)
    await trade.load("Phone,A-1,1000,5\nCase,B-2,100,5")
    await trade.percent(10)
    await trade.request("A-1")
    await trade.request("A-1")
    kept = await trade.request("B-2")
    manual = await trade.sell("A-1", 1000, SaleStatus.PENDING, "manual-1")
    doomed = tuple(
        item.id for item in await trade.sales() if item.external_id != f"shop-order:{kept.id}"
    )
    assert manual.id in doomed

    assert await trade.manage.delete_many(trade.store, doomed) == 3
    await move_prices(trade)

    (left,) = await trade.sales()
    assert (left.external_id, left.total) == (f"shop-order:{kept.id}", Decimal(350))
    assert await rows(run_slot, trade.store) == {
        "sales": 1,
        "sale_items": 1,
        "shop_orders": 1,
        "shop_order_items": 1,
    }


async def test_a_store_cannot_delete_the_sale_or_the_request_of_another(
    db: DatabaseAccess,
) -> None:
    trade, other = await open_trade(db), await open_trade(db)
    await other.load("Phone,A-1,1000,5")
    await other.percent(10)
    order = await other.request("A-1")
    (sale,) = await other.sales()

    assert await trade.manage.delete_many(trade.store, (sale.id,)) == 0

    assert len(await other.sales()) == 1
    assert (await other.orders.get(other.store, order.id)).id == order.id
