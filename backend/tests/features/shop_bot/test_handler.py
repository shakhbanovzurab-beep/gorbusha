"""The store showcase walks through onboarding, catalogue, basket and a request."""

from types import SimpleNamespace
from typing import Any, cast

from gorbusha.core.ai.calls import ModelRef, ModelRoute, Provider
from gorbusha.features.shop_bot.application.assistant import ShopAssistant
from gorbusha.features.shop_bot.application.settings import SettingsPatch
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


async def test_a_store_showcase_takes_a_request_and_delivers_contacts_on_the_platform(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    sc = await showcase(db, description="Телефоны и аксессуары")
    buyer = BotUser(555, "buyer", "Иван")
    await submit(sc, Step(555, buyer, 1, text="/start"))
    assert "телефон" in sc.sender.sent[-1][1].lower()
    await submit(sc, Step(555, buyer, 2, phone="+7 (999) 123-45-67"))
    assert "адрес" in sc.sender.sent[-1][1].lower()
    await submit(sc, Step(555, buyer, 3, text="Москва, Ленина 1"))
    assert "Спасибо" in sc.sender.sent[-2][1]
    assert sc.sender.sent[-1][1] == "🛍️"
    assert "Телефоны и аксессуары" not in sc.sender.sent[-1][1]
    assert labels(sc.sender.keyboards[-1]) == [
        "Каталог",
        "Поиск",
        "Избранное",
        "Корзина",
        "Мои заказы",
        "Мои данные",
        "Связаться",
        "Скачать прайс",
    ]
    assert all(
        "ТехноМир" not in text and "Выберите раздел" not in text
        for _, text in sc.sender.sent + sc.sender.edited
    )
    await submit(sc, Step(555, buyer, 4, callback="catalog", message_id=1))
    assert "Категории" in sc.sender.edited[-1][1]
    assert "phones" in labels(sc.sender.keyboards[-1])
    assert "Другое" not in labels(sc.sender.keyboards[-1])
    phones_data = next(
        button.data for row in sc.sender.keyboards[-1] for button in row if button.text == "phones"
    )
    assert phones_data is not None
    await submit(sc, Step(555, buyer, 5, callback=phones_data, message_id=1))
    assert "phones" in sc.sender.edited[-1][1]
    assert "Phone — 1 000 ₽" in labels(sc.sender.keyboards[-1])
    await submit(sc, Step(555, buyer, 6, callback="p:p1", message_id=1))
    assert "Phone" in sc.sender.edited[-1][1]
    assert "ТехноМир" not in sc.sender.edited[-1][1]
    await submit(sc, Step(555, buyer, 7, callback="add:p1", message_id=1))
    assert "Добавлено" in labels(sc.sender.keyboards[-1])
    await submit(sc, Step(555, buyer, 8, callback="cart", message_id=1))
    assert "Phone — 1 000 ₽ × 1 = 1 000 ₽" in sc.sender.edited[-1][1]
    start = (len(sc.sender.sent), len(sc.sender.edited))
    await submit(sc, Step(555, buyer, 9, callback="checkout", message_id=1))
    assert "Проверьте заявку" in sc.sender.edited[-1][1]
    assert "Иван" in sc.sender.edited[-1][1]
    assert "+79991234567" in sc.sender.edited[-1][1]
    assert "Москва, Ленина 1" in sc.sender.edited[-1][1]
    fresh = sc.sender.sent[start[0] :] + sc.sender.edited[start[1] :]
    assert not any("Как вас зовут" in text or "Укажите адрес" in text for _, text in fresh)
    await submit(sc, Step(555, buyer, 10, callback="place", message_id=1, bot_username="shop_bot"))

    page = await sc.orders.list(sc.account)
    order = page.items[0]
    assert order.status == "new"
    assert order.total == 1000
    assert (order.customer_name, order.customer_username, order.phone, order.address) == (
        "Иван",
        "buyer",
        "+79991234567",
        "Москва, Ленина 1",
    )
    assert all(chat != sc.manager for chat, _ in sc.sender.sent)

    await submit(
        sc,
        Step(
            sc.manager,
            BotUser(sc.manager, "manager", "Менеджер"),
            11,
            callback=f"m:{order.id}:confirmed",
            message_id=50,
        ),
    )
    assert (await sc.orders.get(sc.account, order.id)).status == "confirmed"
    assert any("в работе" in text for _, text in sc.sender.sent)


async def test_search_favorites_and_the_contact_section_are_in_the_menu(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    sc = await showcase(db)
    buyer = BotUser(556, "buyer2", "Пётр")
    next_id = await onboard(sc, buyer, 1)
    await submit(sc, Step(556, buyer, next_id, callback="search", message_id=1))
    assert sc.sender.sent[-1][1] == "Напишите название, бренд или модель — найдём в каталоге!"
    assert labels(sc.sender.keyboards[-1]) == ["Выйти из поиска"]
    await submit(sc, Step(556, buyer, next_id + 1, callback="fav:+:p1", message_id=1))
    assert "В избранном" in labels(sc.sender.keyboards[-1])
    await submit(sc, Step(556, buyer, next_id + 2, callback="favorites", message_id=1))
    assert "Избранное" in sc.sender.edited[-1][1]
    await submit(sc, Step(556, buyer, next_id + 3, callback="fav:-:p1", message_id=1))
    assert "В избранное" in labels(sc.sender.keyboards[-1])
    await submit(sc, Step(556, buyer, next_id + 4, callback="contact", message_id=1))
    assert "📞" in sc.sender.edited[-1][1]
    assert "@manager" in sc.sender.edited[-1][1]
    assert labels(sc.sender.keyboards[-1]) == ["Написать @manager", "← В меню"]
    assert sc.sender.keyboards[-1][0][0].url == "https://t.me/manager"
    await submit(sc, Step(556, buyer, next_id + 5, callback="orders", message_id=1))
    assert "нет заявок" in sc.sender.edited[-1][1]


async def test_the_native_menu_lists_showcase_commands_and_runs_them(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    sc = await showcase(db)
    buyer = BotUser(558, "buyer4", "Ольга")
    next_id = await onboard(sc, buyer, 1)

    commands = await sc.handler.menu_commands(sc.account)
    assert commands is not None
    assert [(item.command, item.description) for item in commands] == [
        ("start", "Открыть меню"),
        ("catalog", "Каталог товаров"),
        ("search", "Поиск товаров"),
        ("favorites", "Избранное"),
        ("cart", "Корзина"),
        ("orders", "Мои заказы"),
        ("profile", "Мои данные"),
        ("contact", "Связаться с продавцом"),
        ("download", "Скачать прайс"),
    ]
    await submit(sc, Step(558, buyer, next_id, text="/cart"))
    assert "Корзина пуста" in sc.sender.sent[-1][1]
    await submit(sc, Step(558, buyer, next_id + 1, text="/catalog@shop_bot"))
    assert "Категории" in sc.sender.sent[-1][1]
    await submit(sc, Step(558, buyer, next_id + 2, text="/profile"))
    assert "Мои данные" in sc.sender.sent[-1][1]
    await submit(sc, Step(558, buyer, next_id + 3, text="/download"))
    assert sc.sender.documents[-1][1] == "gorbusha-catalog.xlsx"
    await sc.settings.write(sc.account, SettingsPatch(enabled=False))
    assert await sc.handler.menu_commands(sc.account) is None


class FakeAi:
    async def chat(self, context: object, route: ModelRoute, request: object) -> object:
        del context, route, request
        return SimpleNamespace(text="Рекомендую **Phone** за 1000 рублей.")


async def test_the_ai_assistant_asks_for_consent_and_answers(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    assistant = ShopAssistant(
        cast("Any", FakeAi()), ModelRoute(ModelRef(Provider.OPENROUTER, "test-model"))
    )
    sc = await showcase(db, assistant=assistant)
    buyer = BotUser(557, "buyer3", "Анна")
    next_id = await onboard(sc, buyer, 1)
    await submit(sc, Step(557, buyer, next_id, callback="ai", message_id=1))
    assert "Ассистент" in sc.sender.edited[-1][1]
    await submit(sc, Step(557, buyer, next_id + 1, callback="ai:yes", message_id=1))
    assert sc.sender.sent[-1][1] == "Напишите название, бренд или модель — найдём в каталоге!"
    await submit(sc, Step(557, buyer, next_id + 2, text="телефон до 2000"))
    assert any("Рекомендую <b>Phone</b> за 1000 рублей." in text for _, text in sc.sender.sent)
    assert labels(sc.sender.keyboards[-1])[-1] == "Выйти из поиска"
