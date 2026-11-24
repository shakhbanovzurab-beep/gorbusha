"""Price-list parsing: headers, values and the row report (G1.2)."""

from decimal import Decimal
from io import BytesIO

import pytest
from openpyxl import Workbook

from gorbusha.features.catalog.domain.imports import (
    ParsedRow,
    PriceListKind,
    RawSheet,
    parse_price_list,
)
from gorbusha.features.catalog.domain.places import OfferPlace, PlaceCategory, PlaceKind
from gorbusha.features.catalog.infrastructure.readers import (
    UnreadablePriceListError,
    read_sheets,
)

HEADER = ("Бренд", "Наименование", "Артикул", "Цена, руб.", "Остаток", "Страна")
ROW = ("Apple", "iPhone 15 128GB", "A-1", "79 990,50", "10", "IN")


def sheet(*rows: tuple[object, ...], name: str = "Sheet1") -> tuple[RawSheet, ...]:
    return (RawSheet(name, rows),)


def test_a_price_sheet_maps_russian_headers_and_values() -> None:
    result = parse_price_list(PriceListKind.PRICE, sheet(HEADER, ROW))

    assert result.fatal is None
    [row] = result.rows
    assert isinstance(row, ParsedRow)
    assert (row.name, row.brand, row.sku) == ("iPhone 15 128GB", "Apple", "A-1")
    assert (row.price, row.stock, row.currency) == (Decimal("79990.50"), 10, "RUB")
    assert (row.storage, row.place is not None and row.place.kind) == ("128 GB", PlaceKind.COUNTRY)


def test_preorder_is_never_in_stock() -> None:
    result = parse_price_list(PriceListKind.PREORDER, sheet(HEADER, ROW))

    [row] = result.rows
    assert row.stock == 0


def test_a_stock_sheet_needs_stock_and_may_omit_price() -> None:
    result = parse_price_list(
        PriceListKind.STOCK,
        sheet(("Наименование", "Остаток"), ("iPhone 15", "10+")),
    )

    [row] = result.rows
    assert (row.price, row.stock) == (None, 10)


def test_a_bad_row_is_reported_and_the_good_one_is_kept() -> None:
    result = parse_price_list(
        PriceListKind.PRICE,
        sheet(HEADER, ROW, ("Apple", "No price", "A-2", "", "1", "IN")),
    )

    assert [row.name for row in result.rows] == ["iPhone 15 128GB"]
    assert (result.skipped, result.errors[0].row, result.errors[0].code) == (
        1,
        3,
        "price_missing",
    )


def test_a_brand_sheet_lists_a_product_then_its_country_offers() -> None:
    result = parse_price_list(
        PriceListKind.PREORDER,
        (
            RawSheet(
                "Apple",
                (
                    ("iPhone 15 128Gb Black  ",),
                    ("18 Nov 🇮🇳 52050",),
                    ("18 Nov 🇦🇪 49900",),
                    ("iPhone 16 128Gb Pink  ",),
                    ("18 Nov 👓 59200",),
                ),
            ),
        ),
    )

    assert result.fatal is None
    assert [(row.name, row.price, row.place) for row in result.rows] == [
        ("iPhone 15 128Gb Black", Decimal("52050"), OfferPlace(PlaceKind.COUNTRY, code="IN")),
        ("iPhone 15 128Gb Black", Decimal("49900"), OfferPlace(PlaceKind.COUNTRY, code="AE")),
        (
            "iPhone 16 128Gb Pink",
            Decimal("59200"),
            OfferPlace(PlaceKind.CATEGORY, category=PlaceCategory.GLASSES, emoji="👓"),
        ),
    ]
    assert {row.brand for row in result.rows} == {"Apple"}
    assert {row.stock for row in result.rows} == {0}


def test_a_product_block_with_a_sku_date_country_price_and_stock() -> None:
    result = parse_price_list(
        PriceListKind.PRICE,
        (
            RawSheet(
                "Apple",
                (
                    ("iPhone 15 128Gb Black", "", "", "", ""),
                    ("MTP03 HN/A", "18 Nov", "🇮🇳 IN", "52 360", 35.0),
                    ("", "", "", "", ""),
                    ("iPhone 15 128Gb Blue", "", "", "", ""),
                    ("MTP43 HN/A", "18 Nov", "🇦🇪 AE", "52 160", 100.0),
                ),
            ),
        ),
    )

    assert [(row.name, row.sku, row.price, row.stock, row.place) for row in result.rows] == [
        (
            "iPhone 15 128Gb Black",
            "MTP03 HN/A",
            Decimal("52360"),
            35,
            OfferPlace(PlaceKind.COUNTRY, code="IN"),
        ),
        (
            "iPhone 15 128Gb Blue",
            "MTP43 HN/A",
            Decimal("52160"),
            100,
            OfferPlace(PlaceKind.COUNTRY, code="AE"),
        ),
    ]


def test_an_inline_stock_sheet_infers_apple_and_a_missing_country() -> None:
    result = parse_price_list(
        PriceListKind.PRICE,
        (
            RawSheet(
                "Лист1",
                (
                    ("14 512GB Blue 🇮🇳   54 850",),
                    ("Apple Watch SE 3 40 Midnight 2025 S/M MEH94   18 500",),
                    ("AirPods 4   8 300",),
                    ("15 128GB White Япония   51 700",),
                ),
            ),
        ),
    )

    assert [(row.brand, row.name, row.price, row.place) for row in result.rows] == [
        (
            "Apple",
            "iPhone 14 512GB Blue",
            Decimal("54850"),
            OfferPlace(PlaceKind.COUNTRY, code="IN"),
        ),
        (
            "Apple",
            "Apple Watch SE 3 40 Midnight 2025 S/M MEH94",
            Decimal("18500"),
            None,
        ),
        ("Apple", "AirPods 4", Decimal("8300"), None),
        (
            "Apple",
            "iPhone 15 128GB White",
            Decimal("51700"),
            OfferPlace(PlaceKind.COUNTRY, code="JP"),
        ),
    ]


def test_a_file_without_a_header_is_fatal() -> None:
    result = parse_price_list(PriceListKind.PRICE, sheet(("a", "b"), ("1", "2")))

    assert (result.fatal, result.rows) == ("no_header", ())


def test_the_header_may_be_below_a_title_row() -> None:
    result = parse_price_list(
        PriceListKind.PRICE,
        sheet(("Прайс-лист",), (), HEADER, ROW),
    )

    assert len(result.rows) == 1


def test_csv_is_read_with_its_delimiter_and_encoding() -> None:
    sheets = read_sheets("price.csv", "text/csv", "Наименование;Цена\nТелефон;1000\n".encode())

    assert sheets[0].rows[0] == ("Наименование", "Цена")
    assert parse_price_list(PriceListKind.PRICE, sheets).rows[0].price == Decimal("1000")


def test_an_xlsx_workbook_is_read_by_calamine() -> None:
    workbook = Workbook()
    sheet = workbook.create_sheet("Price")
    sheet.append(HEADER)
    sheet.append(ROW)
    buffer = BytesIO()
    workbook.save(buffer)

    sheets = read_sheets(
        "price.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        buffer.getvalue(),
    )

    [row] = parse_price_list(PriceListKind.PRICE, sheets).rows
    assert (row.name, row.price) == ("iPhone 15 128GB", Decimal("79990.50"))


def test_an_unknown_file_is_refused() -> None:
    with pytest.raises(UnreadablePriceListError) as raised:
        read_sheets("price.pdf", "application/pdf", b"%PDF")

    assert raised.value.code == "unsupported_file"


def test_a_headerless_stock_list_is_read_as_prices_and_presence() -> None:
    sheet = RawSheet(
        "Лист1",
        (
            ("15 128GB Black 🇮🇳  51 700",),
            ("Apple Watch SE 3 40 Midnight 2025 S/M MEH94  18 500",),
            ("AirPods 4  8 300",),
        ),
    )

    result = parse_price_list(PriceListKind.STOCK, (sheet,))

    assert result.fatal is None
    assert [
        (row.name, row.price, row.stock, row.place.code if row.place else None)
        for row in result.rows
    ] == [
        ("iPhone 15 128GB Black", Decimal("51700"), 1, "IN"),
        ("Apple Watch SE 3 40 Midnight 2025 S/M MEH94", Decimal("18500"), 1, None),
        ("AirPods 4", Decimal("8300"), 1, None),
    ]
