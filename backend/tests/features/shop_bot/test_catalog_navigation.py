"""Price sorting and Back/Forward navigation in the Telegram catalogue."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from gorbusha.features.catalog.contracts.open import OpenProduct
from gorbusha.features.inventory.contracts.assortment import StorefrontProduct
from gorbusha.features.shop_bot.contracts.bot import BotKeyboard, BotUser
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

PRICES = (1000, 3000, 500, 2000, 800, 2500, 1500, 900, 2200, 1100)


def store_products() -> tuple[StorefrontProduct, ...]:
    return tuple(
        StorefrontProduct(
            f"p{index}",
            f"S-{index}",
            f"Phone {index}",
            "Смартфоны",
            Decimal(price),
            5,
            Decimal("100"),
        )
        for index, price in enumerate(PRICES)
    )


def product_labels(keyboard: BotKeyboard) -> list[str]:
    return [label for label in labels(keyboard) if " ₽" in label]


def price_order(keyboard: BotKeyboard) -> list[Decimal]:
    return [
        Decimal(label.rsplit(" — ", 1)[1].replace(" ₽", "").replace(" ", ""))
        if " — " in label
        else Decimal("0")
        for label in product_labels(keyboard)
    ]


async def test_all_products_forward_and_back_keep_the_price_order(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    sc = await showcase(db, products=store_products(), categories=("Смартфоны",))
    buyer = BotUser(611, "buyer", "Иван")
    next_id = await onboard(sc, buyer, 1)

    await submit(sc, Step(611, buyer, next_id, callback="catalog", message_id=1))
    await submit(sc, Step(611, buyer, next_id + 1, callback="all", message_id=1))
    first = sc.sender.keyboards[-1]
    assert labels(first)[:2] == ["Цена ↓", "Цена ↑"]
    assert "⬅️ Назад" in labels(first)
    assert "Вперёд ➡️" in labels(first)
    assert "Категории" not in labels(first)
    assert "Ещё →" not in labels(first)
    assert [button.data for button in first[0]] == ["sort:desc", "sort:asc"]
    navigation = next(
        row for row in first if any(button.data in {"prev", "next"} for button in row)
    )
    assert [button.data for button in navigation] == ["prev", "next"]
    assert price_order(first) == [Decimal(str(price)) for price in PRICES[:8]]

    await submit(sc, Step(611, buyer, next_id + 2, callback="sort:desc", message_id=1))
    descending = price_order(sc.sender.keyboards[-1])
    assert descending == sorted((Decimal(price) for price in PRICES), reverse=True)[:8]

    await submit(sc, Step(611, buyer, next_id + 3, callback="next", message_id=1))
    second = sc.sender.keyboards[-1]
    assert price_order(second) == [Decimal("800"), Decimal("500")]
    assert "Вперёд ➡️" not in labels(second)
    assert "⬅️ Назад" in labels(second)

    await submit(sc, Step(611, buyer, next_id + 4, callback="prev", message_id=1))
    back = sc.sender.keyboards[-1]
    assert price_order(back) == descending
    assert "Вперёд ➡️" in labels(back)

    await submit(sc, Step(611, buyer, next_id + 5, callback="prev", message_id=1))
    assert "Смартфоны" in labels(sc.sender.keyboards[-1])
    assert "Все товары" in labels(sc.sender.keyboards[-1])


async def test_store_category_and_all_products_sort_ascending(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    sc = await showcase(db, products=store_products(), categories=("Смартфоны",))
    buyer = BotUser(612, "buyer2", "Пётр")
    next_id = await onboard(sc, buyer, 1)

    await submit(sc, Step(612, buyer, next_id, callback="catalog", message_id=1))
    category_data = next(
        button.data
        for row in sc.sender.keyboards[-1]
        for button in row
        if button.text == "Смартфоны"
    )
    assert category_data is not None
    await submit(sc, Step(612, buyer, next_id + 1, callback=category_data, message_id=1))
    page = sc.sender.keyboards[-1]
    assert labels(page)[:2] == ["Цена ↓", "Цена ↑"]
    assert "Ещё →" in labels(page)

    await submit(sc, Step(612, buyer, next_id + 2, callback="sort:desc", message_id=1))
    assert (
        price_order(sc.sender.keyboards[-1])
        == sorted((Decimal(price) for price in PRICES), reverse=True)[:8]
    )
    await submit(sc, Step(612, buyer, next_id + 3, callback="next", message_id=1))
    assert price_order(sc.sender.keyboards[-1]) == [Decimal("800"), Decimal("500")]

    await submit(sc, Step(612, buyer, next_id + 4, callback="all", message_id=1))
    await submit(sc, Step(612, buyer, next_id + 5, callback="sort:asc", message_id=1))
    ascending = price_order(sc.sender.keyboards[-1])
    assert ascending == sorted(Decimal(price) for price in PRICES)[:8]


async def test_supplier_all_products_are_sorted_by_price(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    products = tuple(
        OpenProduct(
            product_id=uuid.uuid4(),
            sku=f"S-{index}",
            name=f"Apple iPhone {index}",
            brand="Apple",
            price=Decimal(price),
            currency="RUB",
            stock=5,
            supplier_id=uuid.uuid4(),
            supplier_name="Секретный поставщик",
            updated_at=datetime.now(UTC),
            category="phones",
        )
        for index, price in enumerate((1000, 3000, 500))
    )
    sc = await showcase(
        db, kind=AccountKind.SUPPLIER, supplier_products=products, categories=("phones",)
    )
    buyer = BotUser(613, "buyer3", "Анна")
    next_id = await onboard(sc, buyer, 1)
    await submit(sc, Step(613, buyer, next_id, callback="all", message_id=1))
    assert price_order(sc.sender.keyboards[-1]) == [
        Decimal("1000"),
        Decimal("3000"),
        Decimal("500"),
    ]
    await submit(sc, Step(613, buyer, next_id + 1, callback="sort:desc", message_id=1))
    assert price_order(sc.sender.keyboards[-1]) == [
        Decimal("3000"),
        Decimal("1000"),
        Decimal("500"),
    ]
    await submit(sc, Step(613, buyer, next_id + 2, callback="sort:asc", message_id=1))
    assert price_order(sc.sender.keyboards[-1]) == [
        Decimal("500"),
        Decimal("1000"),
        Decimal("3000"),
    ]
