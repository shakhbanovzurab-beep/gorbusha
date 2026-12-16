"""The persistent Telegram search mode keeps listening until it is left explicitly."""

from decimal import Decimal

from gorbusha.features.inventory.contracts.assortment import StorefrontProduct
from gorbusha.features.shop_bot.contracts.bot import BotUser
from tests.features.shop_bot.support import (
    Step,
    labels,
    onboard,
    showcase,
    submit,
)
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def test_search_mode_keeps_queries_until_exit_and_clears_on_another_section(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    sc = await showcase(db)
    buyer = BotUser(601, "buyer", "Иван")
    next_id = await onboard(sc, buyer, 1)

    await submit(sc, Step(601, buyer, next_id, callback="search", message_id=1))
    assert sc.sender.sent[-1][1] == "Напишите название, бренд или модель — найдём в каталоге!"
    assert labels(sc.sender.keyboards[-1]) == ["Выйти из поиска"]

    await submit(sc, Step(601, buyer, next_id + 1, text="phon"))
    assert "Поиск: phon" in sc.sender.sent[-1][1]
    assert "Phone — 1 000 ₽" in labels(sc.sender.keyboards[-1])
    assert "Выйти из поиска" in labels(sc.sender.keyboards[-1])

    await submit(sc, Step(601, buyer, next_id + 2, text="not-a-product"))
    assert "ничего не нашлось" in sc.sender.sent[-1][1]
    assert "Выйти из поиска" in labels(sc.sender.keyboards[-1])

    await submit(sc, Step(601, buyer, next_id + 3, callback="p:p1", message_id=1))
    assert "Phone" in sc.sender.edited[-1][1]
    await submit(sc, Step(601, buyer, next_id + 4, text="phon"))
    assert "Поиск: phon" in sc.sender.sent[-1][1]
    assert "Выйти из поиска" in labels(sc.sender.keyboards[-1])

    await submit(sc, Step(601, buyer, next_id + 5, callback="search:exit", message_id=1))
    assert "Каталог" in labels(sc.sender.keyboards[-1])
    await submit(sc, Step(601, buyer, next_id + 6, text="phon"))
    assert "Поиск: phon" in sc.sender.sent[-1][1]
    assert "Выйти из поиска" not in labels(sc.sender.keyboards[-1])

    await submit(sc, Step(601, buyer, next_id + 7, callback="search", message_id=1))
    await submit(sc, Step(601, buyer, next_id + 8, callback="catalog", message_id=1))
    assert "Категории" in sc.sender.edited[-1][1]
    await submit(sc, Step(601, buyer, next_id + 9, text="phon"))
    assert "Выйти из поиска" not in labels(sc.sender.keyboards[-1])


async def test_slash_search_also_enters_the_persistent_mode(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    sc = await showcase(db)
    buyer = BotUser(602, "buyer2", "Пётр")
    next_id = await onboard(sc, buyer, 1)
    await submit(sc, Step(602, buyer, next_id, text="/search"))
    assert sc.sender.sent[-1][1] == "Напишите название, бренд или модель — найдём в каталоге!"
    await submit(sc, Step(602, buyer, next_id + 1, text="phone"))
    assert "Phone — 1 000 ₽" in labels(sc.sender.keyboards[-1])
    assert "Выйти из поиска" in labels(sc.sender.keyboards[-1])


async def test_search_mode_keeps_the_live_product_and_shows_the_exact_query_result(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    case = StorefrontProduct("p2", "A-2", "Case", "phones", Decimal("500"), 2, Decimal("200"))
    sc = await showcase(db, products=(case,))
    buyer = BotUser(603, "buyer3", "Анна")
    next_id = await onboard(sc, buyer, 1)
    await submit(sc, Step(603, buyer, next_id, callback="search", message_id=1))
    await submit(sc, Step(603, buyer, next_id + 1, text="case"))
    assert "Case — 500 ₽" in labels(sc.sender.keyboards[-1])
    assert "Выйти из поиска" in labels(sc.sender.keyboards[-1])
    await submit(sc, Step(603, buyer, next_id + 2, callback="add:p2", message_id=1))
    assert "Добавлено" in labels(sc.sender.keyboards[-1])
    await submit(sc, Step(603, buyer, next_id + 3, text="case"))
    assert "Поиск: case" in sc.sender.sent[-1][1]
