"""The store edits a sale awaiting payment, and the buyer's request in the bot follows it."""

import uuid
from decimal import Decimal

import pytest

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.sales.application.composition import AddedLine, Composition, KeptLine
from gorbusha.features.sales.application.reads import SaleFacts
from gorbusha.features.sales.contracts import SaleStatus
from tests.features.shop_bot.trade_world import Trade, open_trade
from tests.harness.connections import fetch_value
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

GOODS = "Phone,A-1,1000,5\nCase,B-2,500,5"
NOTICES = "SELECT count(*) FROM outbox_messages WHERE event_type = 'shop_bot.order.items_changed'"
RECORDED = "SELECT count(*) FROM outbox_messages WHERE event_type = 'sales.sale.recorded'"


async def open_request(db: DatabaseAccess, quantity: int = 5) -> tuple[Trade, uuid.UUID, SaleFacts]:
    """A store with two goods and one buyer's request for the first."""
    trade = await open_trade(db)
    await trade.load(GOODS)
    await trade.percent(10)
    order = await trade.request("A-1", quantity)
    (sale,) = await trade.sales()
    return trade, order.id, sale


def keep(sale: SaleFacts, quantity: int, *added: AddedLine) -> Composition:
    return Composition((KeptLine(sale.items[0].id, quantity),), added)


async def test_quantity_and_a_new_good_reach_the_sale_and_the_request(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    trade, order_id, sale = await open_request(db)

    edited = await trade.manage.edit_lines(
        trade.store, sale.id, keep(sale, 2, AddedLine("b-2", "Case", 3))
    )

    assert [(line.sku, line.quantity, line.price, line.cost) for line in edited.items] == [
        ("A-1", 2, Decimal(1100), Decimal(1000)),
        ("B-2", 3, Decimal(550), Decimal(500)),
    ]
    assert (edited.total, edited.cost, edited.margin) == (
        Decimal(3850),
        Decimal(3500),
        Decimal(350),
    )
    request = await trade.orders.get(trade.store, order_id)
    assert [(line.sku, line.quantity, line.price) for line in request.items] == [
        ("A-1", 2, Decimal(1100)),
        ("B-2", 3, Decimal(550)),
    ]
    assert request.total == edited.total
    assert await fetch_value(run_slot.claimed.connection, NOTICES) == 1


async def test_a_status_from_the_bot_and_new_prices_keep_the_edited_lines(
    db: DatabaseAccess,
) -> None:
    trade, order_id, sale = await open_request(db)
    added = AddedLine("B-2", "Case", 1)
    await trade.manage.edit_lines(trade.store, sale.id, Composition((), (added,)))

    await trade.orders.change_status(trade.store, order_id, "confirmed")
    await trade.percent(50)

    (after,) = await trade.sales()
    request = await trade.orders.get(trade.store, order_id)
    assert [(line.sku, line.quantity, line.price) for line in after.items] == [
        ("B-2", 1, Decimal(750))
    ]
    assert [(line.sku, line.total) for line in request.items] == [("B-2", Decimal(750))]
    assert request.total == after.total == Decimal(750)


async def test_the_same_composition_changes_nothing_and_tells_nobody(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    trade, _, sale = await open_request(db)
    before = await fetch_value(run_slot.claimed.connection, RECORDED)

    same = await trade.manage.edit_lines(trade.store, sale.id, keep(sale, 5))

    assert same == sale
    assert await fetch_value(run_slot.claimed.connection, RECORDED) == before
    assert await fetch_value(run_slot.claimed.connection, NOTICES) == 0


async def test_an_edit_from_a_stale_screen_is_refused(db: DatabaseAccess) -> None:
    trade, _, sale = await open_request(db)
    await trade.manage.edit_lines(trade.store, sale.id, keep(sale, 4))

    with pytest.raises(AppError) as stale:
        await trade.manage.edit_lines(trade.store, sale.id, keep(sale, 1))

    assert stale.value.code == "sale_changed"
    assert (await trade.sale(sale.id)).items[0].quantity == 4


@pytest.mark.parametrize("status", [SaleStatus.PAID, SaleStatus.REFUNDED])
async def test_only_a_sale_awaiting_payment_is_edited(
    db: DatabaseAccess, status: SaleStatus
) -> None:
    trade, order_id, sale = await open_request(db)
    await trade.manage.change_status(trade.store, sale.id, status, "Причина")

    with pytest.raises(AppError) as closed:
        await trade.manage.edit_lines(trade.store, sale.id, keep(sale, 1))

    assert closed.value.code == "sale_not_editable"
    assert (await trade.orders.get(trade.store, order_id)).items[0].quantity == 5


async def test_an_empty_unknown_or_repeated_composition_is_refused(db: DatabaseAccess) -> None:
    trade, order_id, sale = await open_request(db)
    line = KeptLine(sale.items[0].id, 1)
    refused = {
        "sale_items_invalid": (
            Composition((), ()),
            Composition((line, line), ()),
            keep(sale, 1, AddedLine("a-1", "Phone", 1)),
        ),
        "sale_product_unknown": (keep(sale, 1, AddedLine("Z-9", "Чужой товар", 1)),),
    }

    for code, compositions in refused.items():
        for composition in compositions:
            with pytest.raises(AppError) as raised:
                await trade.manage.edit_lines(trade.store, sale.id, composition)
            assert raised.value.code == code
    assert await trade.sale(sale.id) == sale
    assert (await trade.orders.get(trade.store, order_id)).items[0].quantity == 5


async def test_another_store_cannot_edit_the_sale(db: DatabaseAccess) -> None:
    trade, _, sale = await open_request(db)

    with pytest.raises(AppError) as foreign:
        await trade.manage.edit_lines(uuid.uuid4(), sale.id, keep(sale, 1))

    assert foreign.value.code == "sale_not_found"


async def test_a_sale_of_another_channel_is_edited_without_a_request(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    trade = await open_trade(db)
    sale = await trade.sell("A-1", 999, SaleStatus.PENDING, "manual-pending")

    edited = await trade.manage.edit_lines(trade.store, sale.id, keep(sale, 3))

    assert edited.total == Decimal(2997)
    assert await fetch_value(run_slot.claimed.connection, NOTICES) == 0
