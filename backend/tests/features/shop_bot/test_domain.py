"""Pure rules of the Telegram showcase."""

from decimal import Decimal

import pytest

from gorbusha.features.shop_bot.domain.shop import (
    CartLine,
    cart_total,
    clean_name,
    clean_phone,
    may_cancel,
    money,
    next_status,
    quantity,
)


def test_money_is_russian_and_drops_kopecks_when_zero() -> None:
    assert money(Decimal("74990")) == "74 990"
    assert money(Decimal("74990.50")) == "74 990,50"


def test_quantity_and_cart_total() -> None:
    line = CartLine("1", "p1", "SKU", "Phone", Decimal("1000"), 2)

    assert quantity(0) == 1
    assert quantity(10_000) == 9999
    assert cart_total((line,)) == Decimal("2000")


def test_the_status_ladder_and_cancellation() -> None:
    assert [next_status("new"), next_status("confirmed"), next_status("shipped")] == [
        "confirmed",
        "packed",
        "done",
    ]
    assert next_status("done") is None
    assert may_cancel("shipped") is True
    assert may_cancel("done") is False


def test_checkout_fields_are_cleaned() -> None:
    assert clean_name("  Иван   Петров ") == "Иван Петров"
    assert clean_phone("+7 (999) 123-45-67") == "+79991234567"
    with pytest.raises(ValueError, match="phone"):
        clean_phone("abc")
