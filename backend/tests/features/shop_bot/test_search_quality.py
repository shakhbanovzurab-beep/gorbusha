"""The calibrated search answers price questions directly and precisely."""

from decimal import Decimal
from types import SimpleNamespace
from typing import Any, cast

from gorbusha.core.ai.calls import ModelRef, ModelRoute, Provider
from gorbusha.features.inventory.contracts.assortment import StorefrontProduct
from gorbusha.features.shop_bot.application.assistant import ShopAssistant
from gorbusha.features.shop_bot.contracts.bot import BotUser
from tests.features.shop_bot.support import Step, labels, onboard, showcase, submit
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

PRODUCTS = (
    StorefrontProduct("p1", "A-1", "Phone", "phones", Decimal("1000"), 5, Decimal("700")),
    StorefrontProduct(
        "p2", "A-2", "Apple iPhone 15 128Gb", "phones", Decimal("80000"), 5, Decimal("70000")
    ),
    StorefrontProduct(
        "p3",
        "A-3",
        "Apple iPhone 15 Pro 256Gb",
        "phones",
        Decimal("120000"),
        5,
        Decimal("100000"),
    ),
    StorefrontProduct(
        "p4", "A-4", "Samsung Galaxy S26", "phones", Decimal("90000"), 5, Decimal("80000")
    ),
    StorefrontProduct("p5", "A-5", "Case", "accessories", Decimal("500"), 5, Decimal("200")),
    StorefrontProduct(
        "p6", "A-6", "MacBook Air 13", "laptops", Decimal("150000"), 5, Decimal("130000")
    ),
)


async def test_search_finds_the_most_expensive_and_cheapest_goods(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    sc = await showcase(db, products=PRODUCTS, categories=("phones",))
    buyer = BotUser(641, "buyer", "Иван")
    next_id = await onboard(sc, buyer, 1)
    await submit(sc, Step(641, buyer, next_id, callback="search", message_id=1))

    await submit(sc, Step(641, buyer, next_id + 1, text="найди самый дорогой товар в каталоге"))
    expensive = sc.sender.sent[-1][1]
    assert "Самый дорогой товар по запросу" in expensive
    assert "MacBook Air 13" in expensive
    assert "150 000 ₽" in expensive
    assert "Case" not in expensive
    assert "Выйти из поиска" in labels(sc.sender.keyboards[-1])

    await submit(sc, Step(641, buyer, next_id + 2, text="самый дешёвый товар"))
    cheap = sc.sender.sent[-1][1]
    assert "Самый дешёвый товар по запросу" in cheap
    assert "Case" in cheap
    assert "500 ₽" in cheap

    await submit(sc, Step(641, buyer, next_id + 3, text="самый дорогой айфон"))
    assert "Apple iPhone 15 Pro 256Gb" in sc.sender.sent[-1][1]
    assert "120 000 ₽" in sc.sender.sent[-1][1]
    assert "Samsung" not in sc.sender.sent[-1][1]

    await submit(sc, Step(641, buyer, next_id + 4, text="айфон от 50 до 100 тыс"))
    result = "\n".join(labels(sc.sender.keyboards[-1]))
    assert "Apple iPhone 15 128Gb" in result
    assert "Apple iPhone 15 Pro 256Gb" not in result


class NeverCalledAi:
    def __init__(self) -> None:
        self.calls = 0

    async def chat(self, context: object, route: ModelRoute, request: object) -> object:
        del context, route, request
        self.calls += 1
        return SimpleNamespace(text="модель не должна вызываться")


async def test_extreme_search_answers_deterministically_without_the_model(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    ai = NeverCalledAi()
    assistant = ShopAssistant(
        cast("Any", ai), ModelRoute(ModelRef(Provider.OPENROUTER, "test-model"))
    )
    sc = await showcase(db, products=PRODUCTS, categories=("phones",), assistant=assistant)
    buyer = BotUser(642, "buyer2", "Пётр")
    next_id = await onboard(sc, buyer, 1)
    customer = await sc.customers.touch(sc.account, buyer)
    await sc.customers.consent_ai(sc.account, customer.id)
    await submit(sc, Step(642, buyer, next_id, callback="search", message_id=1))
    await submit(sc, Step(642, buyer, next_id + 1, text="найди самый дорогой товар в каталоге"))

    assert ai.calls == 0
    assert "MacBook Air 13" in sc.sender.sent[-1][1]
    assert "Выйти из поиска" in labels(sc.sender.keyboards[-1])
