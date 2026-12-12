"""From the reader's offers to the catalogue importer's rows, over the real example files."""

from decimal import Decimal
from pathlib import Path

import pytest

from gorbusha.features.catalog.application.price_intake_adapter import (
    parse_price_list_intake,
    parsed_row,
)
from gorbusha.features.catalog.contracts.price_lists import ReadOffer
from gorbusha.features.catalog.domain.imports import PriceListKind
from tests.features.catalog.intake_bench import code_reader

PRICES = Path(__file__).resolve().parents[4] / "prices"


def _workbook(pattern: str) -> Path:
    path = next(PRICES.glob(pattern), None)
    if path is None:
        pytest.skip(f"example workbook is absent: {pattern}")
    return path


async def test_all_sheets_of_the_xls_reach_the_importer() -> None:
    path = _workbook("*.xls")
    result = await parse_price_list_intake(
        code_reader(), path.name, path.read_bytes(), PriceListKind.PRICE
    )
    assert len(result.rows) == 2542
    assert result.skipped == 7
    assert result.fatal is None
    first = result.rows[0]
    assert (first.brand, first.name, first.price) == (
        "Apple",
        "Apple iPhone 17 Pro 512GB Deep Blue",
        Decimal("128000"),
    )
    assert first.storage == "512 GB"
    assert first.place is None
    assert {error.code for error in result.errors} == {"price_missing"}


async def test_price_list_and_preorder_keep_their_places() -> None:
    price = _workbook("*Price*List*.xlsx")
    price_result = await parse_price_list_intake(
        code_reader(), price.name, price.read_bytes(), PriceListKind.PRICE
    )
    assert len(price_result.rows) == 543
    assert price_result.rows[0].place is not None
    assert price_result.rows[0].place.code == "IN"
    preorder = _workbook("*ПРЕДЗАКАЗ*.xlsx")
    preorder_result = await parse_price_list_intake(
        code_reader(), preorder.name, preorder.read_bytes(), PriceListKind.PREORDER
    )
    assert len(preorder_result.rows) == 1149
    assert preorder_result.rows[0].stock == 0


async def test_stock_list_reconstructs_a_product_name() -> None:
    path = _workbook("*наличии*.xlsx")
    result = await parse_price_list_intake(
        code_reader(), path.name, path.read_bytes(), PriceListKind.STOCK
    )
    assert len(result.rows) == 116
    first = result.rows[0]
    assert first.name == "Apple iPhone 14 512GB Blue"
    assert (first.storage, first.stock) == ("512 GB", 1)
    assert first.place is not None
    assert first.place.code == "IN"


async def test_an_empty_or_picture_file_is_a_coded_failure() -> None:
    empty = await parse_price_list_intake(code_reader(), "price.xlsx", b"", PriceListKind.PRICE)
    assert (empty.rows, empty.fatal) == ((), "empty_file")
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 32
    picture = await parse_price_list_intake(code_reader(), "price.png", png, PriceListKind.PRICE)
    assert picture.fatal == "image_file"


def _offer(prices: dict[str, Decimal]) -> ReadOffer:
    return ReadOffer("Лист", 2, "Dyson V15", "Dyson", None, None, None, prices, 3, preorder=False)


def test_the_supplier_keeps_the_price_it_pays() -> None:
    both = parsed_row(
        _offer({"purchase": Decimal(45000), "retail": Decimal(59990)}), PriceListKind.PRICE
    )
    assert both is not None
    assert both.price == Decimal(45000)
    bare = parsed_row(
        _offer({"base": Decimal(128000), "wholesale": Decimal(147136)}), PriceListKind.PRICE
    )
    assert bare is not None
    assert bare.price == Decimal(128000)
    retail_only = parsed_row(_offer({"retail": Decimal(59990)}), PriceListKind.PRICE)
    assert retail_only is not None
    assert retail_only.price == Decimal(59990)
    assert parsed_row(_offer({}), PriceListKind.PRICE) is None
    stock = parsed_row(_offer({}), PriceListKind.STOCK)
    assert stock is not None
    assert (stock.price, stock.stock) == (None, 3)
