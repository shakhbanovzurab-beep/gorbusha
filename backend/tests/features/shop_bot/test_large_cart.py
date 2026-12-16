"""A large basket still shows a bounded page and reaches checkout."""

from decimal import Decimal

from gorbusha.features.inventory.contracts.assortment import StorefrontProduct
from gorbusha.features.shop_bot.contracts.bot import BotUser
from gorbusha.features.workspaces.contracts import AccountKind
from tests.features.shop_bot.support import (
    Step,
    labels,
    onboard,
    showcase,
    submit,
)
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def test_a_large_cart_checkout_works_across_pages(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    products = tuple(
        StorefrontProduct(
            f"p{index}",
            f"S-{index}",
            f"Item {index:02d}",
            "phones",
            Decimal("100") + Decimal(index),
            5,
            Decimal("50"),
        )
        for index in range(12)
    )
    sc = await showcase(db, products=products, categories=("phones",))
    buyer = BotUser(631, "buyer", "Иван")
    next_id = await onboard(sc, buyer, 1)
    customer = await sc.customers.touch(sc.account, buyer)
    for product in products:
        item = await sc.catalog.product(sc.account, AccountKind.STORE, product.ref)
        assert item is not None
        await sc.carts.add(sc.account, customer.id, item)

    await submit(sc, Step(631, buyer, next_id, callback="cart", message_id=1))
    first = sc.sender.edited[-1][1]
    assert "стр. 1/2 · 12 поз." in first
    assert len(first) <= 4096
    assert "Оформить" in labels(sc.sender.keyboards[-1])
    await submit(sc, Step(631, buyer, next_id + 1, callback="cp:1", message_id=1))
    second = sc.sender.edited[-1][1]
    assert "стр. 2/2 · 12 поз." in second
    assert "Item 08" in second
    assert "Item 00" not in second
    assert "Оформить" in labels(sc.sender.keyboards[-1])

    plus = next(
        button.data
        for row in sc.sender.keyboards[-1]
        for button in row
        if button.text == "+" and button.data is not None
    )
    await submit(sc, Step(631, buyer, next_id + 2, callback=plus, message_id=1))
    assert "стр. 2/2" in sc.sender.edited[-1][1]

    await submit(sc, Step(631, buyer, next_id + 3, callback="checkout", message_id=1))
    confirmation = sc.sender.edited[-1][1]
    assert "Проверьте заявку" in confirmation
    assert len(confirmation) <= 4096
    assert "Товаров: 12 поз. · 13 шт." in confirmation
    assert "Подтвердить" in labels(sc.sender.keyboards[-1])
    await submit(sc, Step(631, buyer, next_id + 4, callback="place", message_id=1))

    orders = (await sc.orders.list(sc.account)).items
    assert len(orders) == 1
    assert len(orders[0].items) == 12
    assert sum(line.quantity for line in orders[0].items) == 13
    assert orders[0].total == Decimal("1374")
