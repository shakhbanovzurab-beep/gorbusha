"""Bounded Telegram screens for a large basket, confirmation and manager card."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from gorbusha.features.shop_bot.application.order_facts import OrderFacts, OrderLineFacts
from gorbusha.features.shop_bot.application.order_screens import cart, confirm, manager_card
from gorbusha.features.shop_bot.contracts.bot import BotKeyboard
from gorbusha.features.shop_bot.domain.shop import CartLine, cart_total


def _line(index: int, *, name: str | None = None) -> CartLine:
    return CartLine(
        id=str(uuid4()),
        ref=f"p{index}",
        sku=f"S-{index}",
        name=name or f"Товар {index:03d} 128Gb",
        price=Decimal("100") + Decimal(index),
        quantity=1,
    )


def _labels(keyboard: BotKeyboard) -> list[str]:
    return [button.text for row in keyboard for button in row]


def test_cart_paginates_a_large_basket_and_keeps_checkout_reachable() -> None:
    lines = tuple(_line(index) for index in range(20))
    total = cart_total(lines)
    text, keyboard = cart(lines, total)
    assert "стр. 1/3 · 20 поз." in text
    assert len(text) <= 4096
    assert "Оформить" in _labels(keyboard)
    assert "← Назад" not in _labels(keyboard)
    assert "Вперёд →" in _labels(keyboard)
    next_row = next(row for row in keyboard if any(button.data == "cp:1" for button in row))
    assert [button.data for button in next_row] == ["cp:1"]
    assert all(line.name in text for line in lines[:8])
    assert lines[8].name not in text

    middle_text, middle = cart(lines, total, page=1)
    assert "стр. 2/3 · 20 поз." in middle_text
    nav = next(row for row in middle if any(button.data in {"cp:0", "cp:2"} for button in row))
    assert [(button.text, button.data) for button in nav] == [
        ("← Назад", "cp:0"),
        ("Вперёд →", "cp:2"),
    ]
    assert "← В меню" in _labels(middle)
    assert "Оформить" in _labels(middle)
    assert all(button.data.endswith(":1") for row in middle[:8] for button in row if button.data)
    assert cart(lines, total, page=99)[0].count("стр. 3/3") == 1


def test_a_single_cart_page_keeps_the_simple_keyboard() -> None:
    lines = (_line(0),)
    text, keyboard = cart(lines, cart_total(lines))
    assert "стр." not in text
    assert "Оформить" in _labels(keyboard)
    assert _labels(keyboard)[-2:] == ["Очистить", "← Назад"]
    row = next(row for row in keyboard if any(button.text == "+" for button in row))
    assert row[2].data == f"ci:+:{lines[0].id}"


def test_confirm_bounds_a_huge_basket_preview() -> None:
    lines = tuple(
        _line(index, name="Очень длинное название <товара> & " * 5) for index in range(100)
    )
    text, keyboard = confirm(
        "Иван",
        "+79991234567",
        "Москва, Ленина 1",
        lines,
        cart_total(lines),
        username="ivan_p",
    )

    assert len(text) <= 4096
    assert "Проверьте заявку" in text
    assert "Telegram: @ivan_p" in text
    assert "Товаров: 100 поз. · 100 шт." in text
    assert "и ещё" in text
    assert "Итого:" in text
    assert _labels(keyboard) == ["Подтвердить", "Отмена"]


def test_manager_card_bounds_a_huge_order_preview() -> None:
    items = tuple(
        OrderLineFacts(f"S-{index}", f"Очень длинное имя <{index}> & " * 6, Decimal("100"), 2)
        for index in range(100)
    )
    order = OrderFacts(
        id=uuid4(),
        number="БТ-00001",
        status="new",
        customer_name="Иван",
        customer_username="ivan_p",
        phone="+79991234567",
        telegram_user_id=42,
        address="Москва, Ленина 1",
        comment="",
        total=Decimal("20000"),
        currency="RUB",
        created_at=datetime.now(UTC),
        items=items,
    )
    text, keyboard = manager_card(order)

    assert len(text) <= 4096
    assert "Telegram: @ivan_p" in text
    assert "Товаров: 100 поз. · 200 шт." in text
    assert "и ещё" in text
    assert "Итого: <b>20 000 ₽</b>" in text
    assert _labels(keyboard) == ["Подтвердить", "Отменить"]
