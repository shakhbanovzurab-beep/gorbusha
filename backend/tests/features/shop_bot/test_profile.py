"""The buyer's first acquaintance, saved profile and its editing."""

from gorbusha.features.shop_bot.contracts.bot import BotUser
from tests.features.shop_bot.support import Step, labels, showcase, submit
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def test_first_start_takes_telegram_data_and_asks_the_rest(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    sc = await showcase(db)
    buyer = BotUser(901, None, "")
    await submit(sc, Step(901, buyer, 1, text="/start"))
    welcome = sc.sender.sent[-1][1]
    assert "Давайте познакомимся" in welcome
    assert "Как вас зовут" in welcome
    await submit(sc, Step(901, buyer, 2, text="Иван Петров"))
    assert "username" in sc.sender.sent[-1][1].lower()
    await submit(sc, Step(901, buyer, 3, text="@ivan_p"))
    assert "телефон" in sc.sender.sent[-1][1].lower()
    assert any(button.request_contact for row in sc.sender.keyboards[-1] for button in row)
    await submit(sc, Step(901, buyer, 4, phone="+7 (999) 123-45-67"))
    assert "адрес" in sc.sender.sent[-1][1].lower()
    await submit(sc, Step(901, buyer, 5, text="самовывоз"))
    assert "Спасибо" in sc.sender.sent[-2][1]
    assert "Мои данные" in labels(sc.sender.keyboards[-1])

    facts = await sc.customers.touch(sc.account, buyer)
    assert (facts.name, facts.username, facts.phone, facts.address) == (
        "Иван Петров",
        "ivan_p",
        "+79991234567",
        "самовывоз",
    )
    refreshed = await sc.customers.touch(sc.account, BotUser(901, "other_name", "Другое Имя"))
    assert (refreshed.name, refreshed.username) == ("Иван Петров", "ivan_p")

    before = len(sc.sender.sent)
    await submit(sc, Step(901, buyer, 6, text="/start"))
    assert all("Как вас зовут" not in text for _, text in sc.sender.sent[before:])
    assert "Мои данные" in labels(sc.sender.keyboards[-1])


async def test_telegram_name_and_username_are_taken_automatically(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    sc = await showcase(db)
    buyer = BotUser(902, "buyer_tg", "Анна", "Смирнова")
    await submit(sc, Step(902, buyer, 1, text="/start"))
    assert "телефон" in sc.sender.sent[-1][1].lower()
    facts = await sc.customers.touch(sc.account, buyer)
    assert (facts.name, facts.username) == ("Анна Смирнова", "buyer_tg")
    await submit(sc, Step(902, buyer, 2, phone="+79990001122"))
    await submit(sc, Step(902, buyer, 3, text="Казань, Баумана 5"))
    assert "Спасибо" in sc.sender.sent[-2][1]
    assert "Анна Смирнова" in sc.sender.sent[-2][1]


async def test_the_saved_profile_is_editable_from_the_menu(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    sc = await showcase(db)
    buyer = BotUser(903, "buyer_edit", "Иван")
    await submit(sc, Step(903, buyer, 1, text="/start"))
    await submit(sc, Step(903, buyer, 2, phone="+79991234567"))
    await submit(sc, Step(903, buyer, 3, text="Москва, Ленина 1"))
    await submit(sc, Step(903, buyer, 4, callback="profile", message_id=1))
    assert "Мои данные" in sc.sender.edited[-1][1]
    assert "Иван" in sc.sender.edited[-1][1]
    await submit(sc, Step(903, buyer, 5, callback="profile:name", message_id=1))
    assert "Как вас зовут" in sc.sender.edited[-1][1]
    assert labels(sc.sender.keyboards[-1]) == ["Отмена"]
    await submit(sc, Step(903, buyer, 6, text="Пётр Сидоров"))
    assert "Пётр Сидоров" in sc.sender.sent[-1][1]
    await submit(sc, Step(903, buyer, 7, callback="profile:phone", message_id=1))
    assert any(button.request_contact for row in sc.sender.keyboards[-1] for button in row)
    await submit(sc, Step(903, buyer, 8, phone="+79995554433"))
    assert "+79995554433" in sc.sender.sent[-1][1]
    await submit(sc, Step(903, buyer, 9, callback="profile:address", message_id=1))
    await submit(sc, Step(903, buyer, 10, text="Санкт-Петербург, Невский 10"))
    await submit(sc, Step(903, buyer, 11, callback="profile", message_id=1))
    card = sc.sender.edited[-1][1]
    assert "Пётр Сидоров" in card
    assert "+79995554433" in card
    assert "Санкт-Петербург, Невский 10" in card
    facts = await sc.customers.touch(sc.account, buyer)
    assert facts.name == "Пётр Сидоров"
    assert facts.phone == "+79995554433"
    assert facts.address == "Санкт-Петербург, Невский 10"


async def test_checkout_asks_a_missing_telegram_username(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    sc = await showcase(db)
    buyer = BotUser(905, None, "Анна")
    await submit(sc, Step(905, buyer, 1, callback="add:p1", message_id=1))
    await submit(sc, Step(905, buyer, 2, callback="cart", message_id=1))
    await submit(sc, Step(905, buyer, 3, callback="checkout", message_id=1))
    assert "username" in sc.sender.edited[-1][1].lower()
    await submit(sc, Step(905, buyer, 4, text="@anna_tg"))
    assert "телефон" in sc.sender.sent[-1][1].lower()
    await submit(sc, Step(905, buyer, 5, phone="+79991112233"))
    assert "адрес" in sc.sender.sent[-1][1].lower()
    await submit(sc, Step(905, buyer, 6, text="Казань, Баумана 5"))
    assert "Проверьте заявку" in sc.sender.sent[-1][1]
    assert "Telegram: @anna_tg" in sc.sender.sent[-1][1]
    await submit(sc, Step(905, buyer, 7, callback="place", message_id=1))
    order = (await sc.orders.list(sc.account)).items[0]
    assert (order.customer_username, order.phone, order.address) == (
        "anna_tg",
        "+79991112233",
        "Казань, Баумана 5",
    )


async def test_checkout_saves_missing_profile_once_and_reuses_it(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    sc = await showcase(db)
    buyer = BotUser(904, "buyer_checkout", "Анна")
    await submit(sc, Step(904, buyer, 1, callback="add:p1", message_id=1))
    await submit(sc, Step(904, buyer, 2, callback="cart", message_id=1))
    await submit(sc, Step(904, buyer, 3, callback="checkout", message_id=1))
    assert "телефон" in sc.sender.edited[-1][1].lower()
    await submit(sc, Step(904, buyer, 4, phone="+79991112233"))
    assert "адрес" in sc.sender.sent[-1][1].lower()
    await submit(sc, Step(904, buyer, 5, text="Казань, Баумана 5"))
    assert "Проверьте заявку" in sc.sender.sent[-1][1]
    await submit(sc, Step(904, buyer, 6, callback="place", message_id=1))
    facts = await sc.customers.touch(sc.account, buyer)
    assert (facts.phone, facts.address) == ("+79991112233", "Казань, Баумана 5")

    await submit(sc, Step(904, buyer, 7, callback="add:p1", message_id=1))
    await submit(sc, Step(904, buyer, 8, callback="cart", message_id=1))
    before = len(sc.sender.edited)
    await submit(sc, Step(904, buyer, 9, callback="checkout", message_id=1))
    assert "Проверьте заявку" in sc.sender.edited[-1][1]
    assert all(
        "Напишите номер телефона" not in text and "Укажите адрес" not in text
        for _, text in sc.sender.edited[before:]
    )
    await submit(sc, Step(904, buyer, 10, callback="place", message_id=1))
    assert len((await sc.orders.list(sc.account)).items) == 2
