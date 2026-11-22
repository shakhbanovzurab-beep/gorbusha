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
from gorbusha.features.catalog.domain.places import PlaceKind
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
