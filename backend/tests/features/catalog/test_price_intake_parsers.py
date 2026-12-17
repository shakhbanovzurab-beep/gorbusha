"""Routing and parsing of the four real supplier workbook archetypes."""

from datetime import date
from pathlib import Path

import pytest

from gorbusha.features.catalog.domain.categories import ProductCategory, category_of
from gorbusha.features.catalog.domain.price_intake.blocks import BlockContext, parse_blocks
from gorbusha.features.catalog.domain.price_intake.columns import heuristic_plan, parse_table
from gorbusha.features.catalog.domain.price_intake.enums import (
    Availability,
    PriceType,
    SheetKind,
)
from gorbusha.features.catalog.domain.price_intake.inline import TextContext, parse_text_sheet
from gorbusha.features.catalog.domain.price_intake.routing import classify_sheet
from gorbusha.features.catalog.domain.price_intake.sheets import WorkbookData
from gorbusha.features.catalog.infrastructure.price_intake.workbook import read_spreadsheet

PRICES = Path(__file__).resolve().parents[4] / "prices"


def _path(pattern: str) -> Path:
    match = next(PRICES.glob(pattern), None)
    if match is None:
        pytest.skip(f"example workbook is absent: {pattern}")
    return match


class Reader:
    """Reads an example workbook from disk."""

    def read(self, path: Path) -> WorkbookData:
        return WorkbookData(path.name, read_spreadsheet(path.read_bytes()))


@pytest.fixture(scope="module")
def reader() -> Reader:
    return Reader()


def test_price_list_is_a_block_sheet(reader: Reader) -> None:
    workbook = reader.read(_path("*Price*List*.xlsx"))
    assert [classify_sheet(sheet) for sheet in workbook.sheets] == [SheetKind.BLOCKS]
    outcome = parse_blocks(
        workbook.sheets[0],
        BlockContext(2026, PriceType.RETAIL, Availability.IN_STOCK),
    )
    assert len(outcome.rows) == 543
    assert not outcome.quarantine
    first = outcome.rows[0]
    assert (first.brand, first.model, first.storage_gb, first.color) == (
        "Apple",
        "iPhone 15",
        128,
        "Black",
    )
    assert first.sku == "MTP03 HN/A"
    assert first.price == 52360
    assert first.stock_qty == 35
    assert first.region == "IN"
    assert first.delivery_date == date(2026, 11, 18)


def test_preorder_is_a_block_sheet_with_preorder_availability(
    reader: Reader,
) -> None:
    workbook = reader.read(_path("*ПРЕДЗАКАЗ*.xlsx"))
    assert {classify_sheet(sheet) for sheet in workbook.sheets} == {SheetKind.BLOCKS}
    outcome = parse_blocks(
        workbook.sheets[0],
        BlockContext(2026, PriceType.PREORDER, Availability.PREORDER),
    )
    assert len(outcome.rows) == 539
    assert not outcome.quarantine
    first = outcome.rows[0]
    assert (first.price_type, first.availability, first.stock_qty) == (
        PriceType.PREORDER,
        Availability.PREORDER,
        None,
    )
    assert first.price == 52050
    assert first.delivery_date == date(2026, 11, 18)
    hp_sheet = next(sheet for sheet in workbook.sheets if sheet.name == "HP")
    hp = parse_blocks(
        hp_sheet,
        BlockContext(2026, PriceType.PREORDER, Availability.PREORDER, sheet_brand="HP"),
    )
    laptop = next(row for row in hp.rows if row.raw_name.startswith("15 FC0002NW"))
    assert laptop.brand == "HP"
    assert category_of(laptop.raw_name, laptop.brand) is ProductCategory.LAPTOPS


def test_one_c_table_is_mapped_by_headers(reader: Reader) -> None:
    workbook = reader.read(_path("*.xls"))
    assert {classify_sheet(sheet) for sheet in workbook.sheets} == {SheetKind.TABLE}
    sheet = workbook.sheets[0]
    plan = heuristic_plan(sheet)
    assert plan is not None
    assert plan.columns["name"] == 0
    assert [column.price_type for column in plan.price_columns] == [
        PriceType.BASE,
        PriceType.WHOLESALE,
    ]
    outcome = parse_table(sheet, plan, 2026)
    assert len(outcome.rows) == 114
    assert not outcome.quarantine
    assert {row.price_type for row in outcome.rows} == {PriceType.BASE, PriceType.WHOLESALE}


def test_non_numeric_stock_is_in_stock_without_a_quantity(
    reader: Reader,
) -> None:
    workbook = reader.read(_path("*.xls"))
    sheet = workbook.sheets[0]
    plan = heuristic_plan(sheet)
    assert plan is not None
    outcome = parse_table(sheet, plan, 2026)
    limited = [row for row in outcome.rows if row.raw_payload["cells"].get("Склад") == ">5"]
    assert limited
    assert all(row.stock_qty is None for row in limited)
    assert all(row.availability is Availability.IN_STOCK for row in limited)


def test_stock_list_is_free_text(reader: Reader) -> None:
    workbook = reader.read(_path("*наличии*.xlsx"))
    assert [classify_sheet(sheet) for sheet in workbook.sheets] == [SheetKind.TEXT]
    outcome = parse_text_sheet(workbook.sheets[0], TextContext(2026))
    assert len(outcome.rows) == 116
    assert not outcome.quarantine
    first = outcome.rows[0]
    assert (first.brand, first.model, first.storage_gb, first.color) == (
        "Apple",
        "iPhone 14",
        512,
        "Blue",
    )
    assert first.price == 54850
    assert first.region == "IN"


def test_airpods_line_has_no_region_and_a_spaced_price(
    reader: Reader,
) -> None:
    workbook = reader.read(_path("*наличии*.xlsx"))
    outcome = parse_text_sheet(workbook.sheets[0], TextContext(2026))
    airpods = [row for row in outcome.rows if row.raw_name.startswith("AirPods")]
    assert airpods
    assert all(row.region is None for row in airpods)
    assert (airpods[0].price or 0) > 0
