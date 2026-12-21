"""The accepted-request message replaces the confirmation and expires after ten minutes."""

import asyncio

import pytest

from gorbusha.features.shop_bot.application import flow_checkout
from gorbusha.features.shop_bot.contracts.bot import BotUser
from tests.features.shop_bot.support import (
    Showcase,
    Step,
    labels,
    onboard,
    showcase,
    submit,
)
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


def test_the_accepted_message_lifetime_is_ten_minutes() -> None:
    assert flow_checkout.ACCEPTED_DELETE_SECONDS == 600.0


async def _confirm(
    sc: Showcase,
    buyer: BotUser,
    next_id: int,
    message_id: int,
) -> int:
    await submit(sc, Step(buyer.id, buyer, next_id, callback="add:p1", message_id=1))
    await submit(sc, Step(buyer.id, buyer, next_id + 1, callback="cart", message_id=1))
    await submit(sc, Step(buyer.id, buyer, next_id + 2, callback="checkout", message_id=1))
    assert "Проверьте заявку" in sc.sender.edited[-1][1]
    assert labels(sc.sender.keyboards[-1]) == ["Подтвердить", "Отмена"]
    await submit(sc, Step(buyer.id, buyer, next_id + 3, callback="place", message_id=message_id))
    return next_id + 4


async def test_confirmation_is_replaced_by_accepted_message_and_deleted_later(
    db: DatabaseAccess, run_slot: RunSlot, monkeypatch: pytest.MonkeyPatch
) -> None:
    del run_slot
    monkeypatch.setattr(flow_checkout, "ACCEPTED_DELETE_SECONDS", 0.01)
    sc = await showcase(db)
    buyer = BotUser(651, "buyer", "Иван")
    next_id = await onboard(sc, buyer, 1)
    before = len(sc.sender.sent)
    await _confirm(sc, buyer, next_id, message_id=42)

    accepted = sc.sender.edited[-1][1]
    assert accepted == (
        "Ваша заявка на рассмотрении. Продавец проверит и подтвердит актуальные цены перед оплатой."
    )
    assert "Проверьте заявку" not in accepted
    accepted_keyboard = next(
        keyboard for keyboard in sc.sender.keyboards if labels(keyboard) == ["В меню"]
    )
    assert accepted_keyboard[0][0].data == "menu"
    assert all("на рассмотрении" not in text for _, text in sc.sender.sent[before:])

    await asyncio.sleep(0.05)
    assert any(
        target.chat_id == buyer.id and message_id == 42 for target, message_id in sc.sender.deleted
    )


async def test_the_menu_button_opens_the_menu_and_cancels_the_deletion(
    db: DatabaseAccess, run_slot: RunSlot, monkeypatch: pytest.MonkeyPatch
) -> None:
    del run_slot
    monkeypatch.setattr(flow_checkout, "ACCEPTED_DELETE_SECONDS", 0.05)
    sc = await showcase(db)
    buyer = BotUser(652, "buyer2", "Пётр")
    next_id = await onboard(sc, buyer, 1)
    next_id = await _confirm(sc, buyer, next_id, message_id=50)

    await submit(sc, Step(652, buyer, next_id, callback="menu", message_id=50))
    assert "Каталог" in labels(sc.sender.keyboards[-1])
    assert "на рассмотрении" not in sc.sender.edited[-1][1]
    await asyncio.sleep(0.12)
    assert not any(
        target.chat_id == buyer.id and message_id == 50 for target, message_id in sc.sender.deleted
    )
