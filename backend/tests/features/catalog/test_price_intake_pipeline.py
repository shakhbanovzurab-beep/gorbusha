"""The full pipeline over the real example files, plus the fingerprint cache."""

from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from gorbusha.features.catalog.application.price_intake.contracts import (
    MappingOutcome,
    SupplierContext,
    TextOutcome,
)
from gorbusha.features.catalog.application.price_intake.pipeline import PriceIntakePipeline
from gorbusha.features.catalog.domain.price_intake.columns import ColumnPlan, heuristic_plan
from gorbusha.features.catalog.domain.price_intake.fingerprint import structure_fingerprint
from gorbusha.features.catalog.domain.price_intake.inline import TextContext, parse_text_sheet
from gorbusha.features.catalog.domain.price_intake.models import CanonicalRow
from gorbusha.features.catalog.domain.price_intake.sheets import RawSheet
from gorbusha.features.catalog.infrastructure.price_intake.cache import JsonFileCache
from gorbusha.features.catalog.infrastructure.price_intake.mapping import LlmSheetMapper
from gorbusha.features.catalog.infrastructure.price_intake.workbook import CalamineWorkbookReader

PRICES = Path(__file__).resolve().parents[4] / "prices"


class FakeMapper:
    """Returns the deterministic plan and counts calls."""

    def __init__(self) -> None:
        self.calls = 0

    async def plan_for(
        self, sheet: RawSheet, heuristic: ColumnPlan | None, context: SupplierContext
    ) -> MappingOutcome:
        self.calls += 1
        return MappingOutcome(heuristic, "heuristic")


class FakeExtractor:
    """Reads free text with the deterministic parser, as the production fallback does."""

    async def extract(self, sheet: RawSheet, context: SupplierContext) -> TextOutcome:
        outcome = parse_text_sheet(sheet, TextContext(context.default_year))
        return TextOutcome(outcome.rows, outcome.quarantine)


def _files() -> list[Path]:
    if not PRICES.is_dir():
        pytest.skip("example workbooks are absent")
    files = sorted(PRICES.glob("*"))
    if not files:
        pytest.skip("example workbooks are absent")
    return files


def _summary(summaries: dict[str, dict[str, Any]], fragment: str) -> dict[str, Any]:
    return next(value for key, value in summaries.items() if fragment in key)


async def test_every_file_parses_and_rejects_only_broken_rows() -> None:
    pipeline = PriceIntakePipeline(CalamineWorkbookReader(), FakeMapper(), FakeExtractor())
    results = [await pipeline.parse_file(path) for path in _files()]
    summaries = {result.filename: result.summary() for result in results}
    price_list = _summary(summaries, "Price - List")
    assert (price_list["parsed"], price_list["quarantined"]) == (543, 0)
    preorder = _summary(summaries, "ПРЕДЗАКАЗ")
    assert (preorder["parsed"], preorder["quarantined"]) == (1149, 0)
    table = _summary(summaries, "29.11")
    assert (table["parsed"], table["quarantined"]) == (5084, 7)
    stock = _summary(summaries, "наличии")
    assert (stock["parsed"], stock["quarantined"]) == (116, 0)
    assert all(summary["fatal"] is None for summary in summaries.values())


async def test_three_samples_from_each_file() -> None:
    pipeline = PriceIntakePipeline(CalamineWorkbookReader(), FakeMapper(), FakeExtractor())
    samples: dict[str, list[CanonicalRow]] = {}
    for path in _files():
        result = await pipeline.parse_file(path)
        samples[result.filename] = list(result.rows[:3])
    assert all(len(rows) == 3 for rows in samples.values())
    price_list = _sample(samples, "Price - List")[0]
    assert (price_list.brand, price_list.model, price_list.price) == (
        "Apple",
        "iPhone 15",
        Decimal("52360"),
    )
    assert price_list.delivery_date == date(2026, 11, 18)
    preorder = _sample(samples, "ПРЕДЗАКАЗ")[0]
    assert (preorder.price_type.value, preorder.availability.value) == ("preorder", "preorder")
    table = _sample(samples, "29.11")[0]
    assert (table.brand, table.model, table.storage_gb) == ("Apple", "iPhone 17 Pro", 512)
    stock = _sample(samples, "наличии")[0]
    assert (stock.model, stock.storage_gb, stock.color, stock.price) == (
        "iPhone 14",
        512,
        "Blue",
        Decimal("54850"),
    )


def _sample(samples: dict[str, list[CanonicalRow]], fragment: str) -> list[CanonicalRow]:
    return next(value for key, value in samples.items() if fragment in key)


def test_fingerprint_survives_price_changes() -> None:
    header = ("Наименование", "Цена")
    first = RawSheet("Sheet", (header, ("iPhone 15 128GB", 52000), ("iPhone 16", 61000)))
    second = RawSheet("Sheet", (header, ("iPhone 15 128GB", 53000), ("iPhone 16", 62000)))
    assert structure_fingerprint(first) == structure_fingerprint(second)


def test_fingerprint_changes_when_columns_change() -> None:
    first = RawSheet("Sheet", (("Наименование", "Цена"), ("iPhone 15", 52000)))
    second = RawSheet("Sheet", (("Наименование", "Цена", "Склад"), ("iPhone 15", 52000, 1)))
    assert structure_fingerprint(first) != structure_fingerprint(second)


class _PlanClient:
    """A model that returns one fixed column plan."""

    def __init__(self, plan: dict[str, Any]) -> None:
        self.plan = plan
        self.calls = 0

    async def complete_json(
        self,
        *,
        schema_name: str,
        schema: dict[str, Any],
        system: str,
        user: str,
        max_tokens: int,
    ) -> dict[str, Any]:
        self.calls += 1
        return self.plan

    async def aclose(self) -> None:
        return None


async def test_column_mapping_is_cached_by_structure(tmp_path: Path) -> None:
    workbook = CalamineWorkbookReader().read(next(PRICES.glob("*.xls")))
    sheet = workbook.sheets[0]
    heuristic = heuristic_plan(sheet)
    assert heuristic is not None
    client = _PlanClient(heuristic.model_dump(mode="json"))
    mapper = LlmSheetMapper(client, JsonFileCache(tmp_path))
    context = SupplierContext(workbook.filename, "supplier", 2026)
    first = await mapper.plan_for(sheet, heuristic, context)
    second = await mapper.plan_for(sheet, heuristic, context)
    assert first.source == "llm"
    assert second.source == "cache"
    assert client.calls == 1
    assert first.plan == heuristic
