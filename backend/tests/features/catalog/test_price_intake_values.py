"""Primitive parsers of the intake: amounts, stock, dates, regions and product names."""

from datetime import date
from decimal import Decimal

import pytest

from gorbusha.features.catalog.domain.price_intake.amounts import parse_amount, parse_money
from gorbusha.features.catalog.domain.price_intake.enums import StockHint
from gorbusha.features.catalog.domain.price_intake.products import (
    infer_brand,
    looks_like_sku,
    ram_storage,
    split_name,
)
from gorbusha.features.catalog.domain.price_intake.regions import detect_region, strip_region
from gorbusha.features.catalog.domain.price_intake.values import (
    parse_date,
    parse_stock,
    trailing_amount,
)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("52 360", Decimal("52360")),
        ("52 360 ₽", Decimal("52360")),
        ("1 234,50", Decimal("1234.50")),
        (52360.0, Decimal("52360.0")),
        ("128GB", None),
        (">5", None),
        ("", None),
        ("1,299.00", Decimal("1299.00")),
        ("1.299,00", Decimal("1299.00")),
        ("$1,299", Decimal("1299")),
        ("1'299.-", Decimal("1299")),
        ("12.990", Decimal("12990")),
        ("12,5", Decimal("12.5")),
        ("1.299.000", Decimal("1299000")),
        ("1,2,3", None),
        ("100-200", None),
        ("Цена 1000", None),
    ],
)
def test_parse_amount(value: object, expected: Decimal | None) -> None:
    assert parse_amount(value) == expected  # type: ignore[arg-type]  # сырое значение ячейки


def test_trailing_amount_keeps_the_product_prefix() -> None:
    split = trailing_amount("15 128GB Black 🇮🇳  51 700")
    assert split is not None
    assert split[0] == "15 128GB Black 🇮🇳"
    assert split[1] == Decimal("51700")


@pytest.mark.parametrize(
    ("value", "quantity", "hint"),
    [
        ("5", 5, StockHint.IN_STOCK),
        (">5", None, StockHint.IN_STOCK),
        ("нет", 0, StockHint.OUT_OF_STOCK),
        ("под заказ", None, StockHint.PREORDER),
        (0, 0, StockHint.OUT_OF_STOCK),
        ("", None, StockHint.UNKNOWN),
    ],
)
def test_parse_stock(value: object, quantity: int | None, hint: StockHint) -> None:
    stock = parse_stock(value)  # type: ignore[arg-type]  # сырое значение ячейки
    assert (stock.quantity, stock.hint) == (quantity, hint)


def test_parse_date_uses_the_workbook_year() -> None:
    assert parse_date("18 Nov", 2026) == date(2026, 11, 18)
    assert parse_date("18.11.26", 2026) == date(2026, 11, 18)
    assert parse_date("2026-11-18", 2026) == date(2026, 11, 18)
    assert parse_date("128GB", 2026) is None


def code_of(text: str) -> str | None:
    """The code of the region the text names, or None when it names none."""
    region = detect_region(text)
    return None if region is None else region.code


def test_regions_come_from_flags_names_and_standalone_codes() -> None:
    assert code_of("🇮🇳 IN") == "IN"
    assert code_of("🇪🇺") == "EU"
    assert code_of("Индия") == "IN"
    assert detect_region("512GB") is None
    assert strip_region("15 128GB Black 🇮🇳") == "15 128GB Black"


def test_product_name_splits_into_canonical_fields() -> None:
    parts = split_name("iPhone 15 128Gb Black", brand="Apple")
    assert parts.brand == "Apple"
    assert parts.model == "iPhone 15"
    assert (parts.ram_gb, parts.storage_gb, parts.color) == (None, 128, "Black")


def test_ram_and_storage_pair() -> None:
    assert ram_storage("Poco F8 Pro 12+ 256Gb Black") == (12, 256)
    assert ram_storage("Galaxy A07s 4/128GB") == (4, 128)
    assert ram_storage("MacBook 16Gb/512Gb SSD") == (16, 512)
    assert ram_storage("iPhone 17 Pro 512GB") == (None, 512)


def test_bare_iphone_model_gets_its_family() -> None:
    parts = split_name("17 Pro Max 256GB Blue", sheet_name="Лист1")
    assert parts.brand == "Apple"
    assert parts.model == "iPhone 17 Pro Max"


def test_sku_detection_rejects_storage_and_short_model_numbers() -> None:
    assert looks_like_sku("MTP03 HN/A")
    assert looks_like_sku("SM-A077FZGGCAU")
    assert not looks_like_sku("128GB")
    assert not looks_like_sku("S24")
    assert not looks_like_sku("AirPods")


def test_sheet_brand_wins_over_name_and_generic_sheet_is_ignored() -> None:
    assert infer_brand("A65 F/DS", "Samsung") == "Samsung"
    assert infer_brand("Samsung Galaxy A07s", "Смартфоны") == "Samsung"
    assert infer_brand("15 FC0002NW 15.6 AMD Ryzen 7-5825U", "HP") == "HP"
    assert infer_brand("15 FC0002NW 15.6 AMD Ryzen 7-5825U") != "Apple"
    assert infer_brand("15 128GB Black", "Лист1") == "Apple"


def test_a_printed_currency_is_kept_with_the_amount() -> None:
    assert parse_money("99.90 USD") == (Decimal("99.90"), "USD")
    assert parse_money("12990р.") == (Decimal("12990"), "RUB")
    assert parse_money("rubber 10") is None
