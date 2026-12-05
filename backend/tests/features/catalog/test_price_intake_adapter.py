"""The bridge from the universal intake to the catalogue importer."""

from decimal import Decimal
from pathlib import Path

import pytest

from gorbusha.features.catalog.application.price_intake_adapter import (
    parse_price_list_intake,
)
from gorbusha.features.catalog.domain.imports import PriceListKind
from gorbusha.features.catalog.infrastructure.price_intake.settings import PriceParserSettings

PRICES = Path(__file__).resolve().parents[4] / "prices"


def _workbook(pattern: str) -> Path:
    path = next(PRICES.glob(pattern), None)
    if path is None:
        pytest.skip(f"example workbook is absent: {pattern}")
    return path


def _settings(tmp_path: Path) -> PriceParserSettings:
    return PriceParserSettings(llm_enabled=False, cache_dir=tmp_path)


async def test_all_sheets_of_the_xls_reach_the_importer(tmp_path: Path) -> None:
    path = _workbook("*.xls")
    result = await parse_price_list_intake(
        path.name, path.read_bytes(), PriceListKind.PRICE, _settings(tmp_path)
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


async def test_price_list_and_preorder_keep_their_places(tmp_path: Path) -> None:
    price = _workbook("*Price*List*.xlsx")
    price_result = await parse_price_list_intake(
        price.name, price.read_bytes(), PriceListKind.PRICE, _settings(tmp_path)
    )
    assert len(price_result.rows) == 543
    assert price_result.rows[0].place is not None
    assert price_result.rows[0].place.code == "IN"
    preorder = _workbook("*ПРЕДЗАКАЗ*.xlsx")
    preorder_result = await parse_price_list_intake(
        preorder.name, preorder.read_bytes(), PriceListKind.PREORDER, _settings(tmp_path)
    )
    assert len(preorder_result.rows) == 1149
    assert preorder_result.rows[0].stock == 0


async def test_stock_list_reconstructs_a_product_name(tmp_path: Path) -> None:
    path = _workbook("*наличии*.xlsx")
    result = await parse_price_list_intake(
        path.name, path.read_bytes(), PriceListKind.STOCK, _settings(tmp_path)
    )
    assert len(result.rows) == 116
    first = result.rows[0]
    assert first.name == "Apple iPhone 14 512GB Blue"
    assert first.storage == "512 GB"
    assert first.stock == 1
    assert first.place is not None
    assert first.place.code == "IN"


async def test_an_unsupported_file_is_a_coded_failure(tmp_path: Path) -> None:
    result = await parse_price_list_intake(
        "price.pdf", b"%PDF", PriceListKind.PRICE, _settings(tmp_path)
    )
    assert (result.rows, result.fatal) == ((), "unsupported_file")
