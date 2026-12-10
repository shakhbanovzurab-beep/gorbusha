"""Reading a store's price-list sheets: headers, brand blocks and refusals."""

from decimal import Decimal

from gorbusha.features.inventory.domain.imports import SourceSheet, parse_product_sheets


def test_the_parser_reads_russian_headers_and_both_prices() -> None:
    outcome = parse_product_sheets(
        (
            SourceSheet(
                "Прайс",
                (
                    ("Наименование", "Артикул", "Закупка", "Цена продажи", "Остаток"),
                    ("Phone", "P-1", "1 000,50", "1 500", "3"),
                    ("Case", "", "200", "", "есть"),
                    ("", "X-1", "100", "200", "1"),
                ),
            ),
        )
    )

    first, second = outcome.rows
    assert (first.name, first.sku, first.stock) == ("Phone", "P-1", 3)
    assert (first.purchase_price, first.retail_price) == (
        Decimal("1000.50"),
        Decimal("1500.00"),
    )
    assert second.name == "Case"
    assert second.sku.startswith("AUTO-")
    assert (second.retail_price, second.stock) == (None, 1)
    assert outcome.skipped == 1
    assert outcome.problems[0].code == "name_required"


def test_a_generic_price_is_the_purchase_price_and_stock_may_stand_alone() -> None:
    generic = parse_product_sheets((SourceSheet("Sheet1", (("Товар", "Цена"), ("Phone", "999"))),))
    stock_only = parse_product_sheets(
        (SourceSheet("Sheet1", (("Товар", "Количество"), ("Phone", "12"))),)
    )

    assert generic.rows[0].purchase_price == Decimal("999.00")
    assert stock_only.rows[0].purchase_price is None
    assert stock_only.rows[0].stock == 12


def test_a_brand_block_sheet_without_a_header_is_read_from_offers() -> None:
    outcome = parse_product_sheets(
        (
            SourceSheet(
                "Apple",
                (
                    ("iPhone 15 128Gb Black",),
                    ("18 Nov 🇮🇳 52050",),
                    ("18 Nov 🇦🇪 53000",),
                    ("iPhone 15 128Gb Blue",),
                    ("18 Nov 🇮🇳 51850",),
                ),
            ),
        )
    )

    black, blue = outcome.rows
    assert (black.name, black.purchase_price, black.category) == (
        "iPhone 15 128Gb Black",
        Decimal("52050.00"),
        "Apple",
    )
    assert (black.memory, black.color, black.country) == ("128 ГБ", "Black", "Индия")
    assert (blue.name, blue.purchase_price) == ("iPhone 15 128Gb Blue", Decimal("51850.00"))
    assert black.sku.startswith("AUTO-")


def test_common_header_variants_and_currency_suffixes_are_read() -> None:
    outcome = parse_product_sheets(
        (
            SourceSheet(
                "Прайс",
                (
                    (
                        "Наименование товара",
                        "Артикул",
                        "Цена, руб.",
                        "Кол-во на складе",
                        "Память",
                        "Цвет",
                        "Страна",
                    ),
                    ("Phone", "P-1", "12 345,67 руб.", "7", "256 ГБ", "Чёрный", "Китай"),
                ),
            ),
        )
    )

    assert outcome.fatal is None
    row = outcome.rows[0]
    assert (row.purchase_price, row.stock) == (Decimal("12345.67"), 7)
    assert (row.memory, row.color, row.country) == ("256 ГБ", "Чёрный", "Китай")


def test_a_sheet_without_a_product_header_is_fatal() -> None:
    outcome = parse_product_sheets((SourceSheet("Sheet1", (("Что-то", "Другое"), ("1", "2"))),))
    assert outcome.fatal == "no_header"
    assert outcome.rows == ()
