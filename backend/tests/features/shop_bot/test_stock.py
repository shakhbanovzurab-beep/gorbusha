"""The showcase never orders more than the store has in stock."""

import asyncio
from decimal import Decimal

from gorbusha.features.inventory.contracts.assortment import StorefrontProduct
from gorbusha.features.shop_bot.contracts.bot import BotUser
from tests.features.shop_bot.support import (
    PRODUCT,
    Step,
    labels,
    onboard,
    showcase,
    submit,
)
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def test_add_shows_the_available_stock_for_half_a_second(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    limited = StorefrontProduct("p1", "A-1", "Phone", "phones", Decimal("1000"), 2, Decimal("700"))
    sc = await showcase(db, products=(limited,), categories=("phones",))
    buyer = BotUser(801, "buyer", "Иван")
    next_id = await onboard(sc, buyer, 1)
    await submit(sc, Step(801, buyer, next_id, callback="add:p1", message_id=1))
    await submit(sc, Step(801, buyer, next_id + 1, callback="add:p1", message_id=1))
    await submit(sc, Step(801, buyer, next_id + 2, callback="add:p1", message_id=1))
    assert "Доступно 2 шт." in labels(sc.sender.keyboards[-1])
    lines = await sc.carts.lines(sc.account, (await sc.customers.touch(sc.account, buyer)).id)
    assert [line.quantity for line in lines] == [2]
    await asyncio.sleep(0.6)
    assert "В корзину" in labels(sc.sender.keyboards[-1])
    assert "Доступно 2 шт." not in labels(sc.sender.keyboards[-1])

    await submit(sc, Step(801, buyer, next_id + 3, callback="cart", message_id=1))
    row = sc.sender.keyboards[-1][0]
    plus = next(button for button in row if button.text == "+")
    assert plus.data is not None
    await submit(sc, Step(801, buyer, next_id + 4, callback=plus.data, message_id=1))
    assert "Доступно 2 шт." in labels(sc.sender.keyboards[-1])
    lines = await sc.carts.lines(sc.account, (await sc.customers.touch(sc.account, buyer)).id)
    assert [line.quantity for line in lines] == [2]
    await asyncio.sleep(0.6)
    assert "+" in labels(sc.sender.keyboards[-1])


async def test_checkout_refuses_when_stock_dropped_below_the_cart(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    sc = await showcase(db, products=(PRODUCT,), categories=("phones",))
    buyer = BotUser(802, "buyer", "Иван")
    next_id = await onboard(sc, buyer, 1)
    await submit(sc, Step(802, buyer, next_id, callback="add:p1", message_id=1))
    await submit(sc, Step(802, buyer, next_id + 1, callback="add:p1", message_id=1))
    assert sc.assortment is not None
    sc.assortment.set_stock("p1", 0)
    await submit(sc, Step(802, buyer, next_id + 2, callback="cart", message_id=1))
    await submit(sc, Step(802, buyer, next_id + 3, callback="checkout", message_id=1))
    assert any("закончился" in text for _, text in sc.sender.sent)
    assert (await sc.orders.list(sc.account)).items == ()

    sc.assortment.set_stock("p1", 1)
    await submit(sc, Step(802, buyer, next_id + 4, callback="checkout", message_id=1))
    assert any("доступно 1 шт." in text for _, text in sc.sender.sent)
    assert (await sc.orders.list(sc.account)).items == ()
