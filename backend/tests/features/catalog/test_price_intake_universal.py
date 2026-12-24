"""Universal sheet analysis: every sheet goes through the model and any layout is planned."""

from datetime import date
from decimal import Decimal

from gorbusha.core.documents.extraction import DocumentReader
from gorbusha.features.catalog.application.price_intake.pipeline import PriceIntakePipeline
from gorbusha.features.catalog.domain.price_intake.blocks import BlockContext, parse_blocks
from gorbusha.features.catalog.domain.price_intake.enums import Availability, PriceType, SheetKind
from gorbusha.features.catalog.domain.price_intake.headers import PriceColumn
from gorbusha.features.catalog.domain.price_intake.inline import TextContext, parse_text_sheet
from gorbusha.features.catalog.domain.price_intake.ports import (
    MappingOutcome,
    SupplierContext,
    TextOutcome,
)
from gorbusha.features.catalog.domain.price_intake.routing import classify_sheet
from gorbusha.features.catalog.domain.price_intake.sheet_plan import SheetPlan
from gorbusha.features.catalog.domain.price_intake.sheets import RawSheet, WorkbookData
from gorbusha.features.catalog.infrastructure.price_intake.cache import IntakeCache
from gorbusha.features.catalog.infrastructure.price_intake.files import PriceFileReader
from gorbusha.features.catalog.infrastructure.price_intake.mapping import LlmSheetMapper

HEADING = ("Samsung Galaxy A06 4+ 64Gb Black",) * 5
OFFER = ("38732288117", "21 Dec", "🇹🇭 TH", "11 300", 34)


class RecordingMapper:
    """Returns one plan for every sheet and records which sheets the model analyzed."""

    def __init__(self, plan: SheetPlan | None) -> None:
        self.plan = plan
        self.seen: list[str] = []

    async def plan_for(
        self, sheet: RawSheet, heuristic: object, context: SupplierContext
    ) -> MappingOutcome:
        del heuristic, context
        self.seen.append(sheet.name)
        return MappingOutcome(self.plan, "llm")


class CodeExtractor:
    """Reads text lines with the deterministic parser."""

    async def extract(self, sheet: RawSheet, context: SupplierContext) -> TextOutcome:
        outcome = parse_text_sheet(sheet, TextContext(context.default_year))
        return TextOutcome(outcome.rows, outcome.quarantine)

    async def read_lines(
        self,
        sheet: str,
        lines: tuple[tuple[int, str], ...],
        context: SupplierContext,
        own: frozenset[int] | None = None,
    ) -> TextOutcome:
        del sheet, lines, context, own
        return TextOutcome()


def blocks_plan() -> SheetPlan:
    return SheetPlan(
        layout=SheetKind.BLOCKS,
        columns={"sku": 0, "delivery_date": 1, "region": 2, "stock": 4},
        price_columns=(PriceColumn(column=3, price_type=PriceType.BASE),),
        name_from_above=True,
        sheet_brand="Samsung",
        default_currency="RUB",
    )


async def test_model_analyzes_every_sheet_and_applies_a_block_plan() -> None:
    sheet = RawSheet("Samsung", (HEADING, OFFER))
    mapper = RecordingMapper(blocks_plan())
    pipeline = PriceIntakePipeline(PriceFileReader(DocumentReader()), mapper, CodeExtractor())
    result = await pipeline.parse_workbook(WorkbookData("Price - List 19.12.26.xlsx", (sheet,)))

    assert mapper.seen == ["Samsung"]
    assert result.sheets[0].kind is SheetKind.BLOCKS
    assert result.sheets[0].used_llm
    assert not result.quarantine
    row = result.rows[0]
    assert (row.brand, row.raw_name, row.sku) == (
        "Samsung",
        "Samsung Galaxy A06 4+ 64Gb Black",
        "38732288117",
    )
    assert (row.price, row.stock_qty, row.region, row.delivery_date) == (
        Decimal("11300"),
        34,
        "TH",
        date(2026, 12, 21),
    )


async def test_a_plan_that_misses_the_prices_gives_way_to_the_code() -> None:
    # Лист «Marshall»: план модели принял страну и цену за другие колонки, и строка теряла цену.
    offer = ("07292774525", "25 Dec", "🎧", "6 500", 114.0)
    sheet = RawSheet("Marshall", (("Marshall Minor IV Black",) * 5, offer))
    plan = SheetPlan(
        layout=SheetKind.BLOCKS,
        columns={"sku": 0, "delivery_date": 1, "stock": 3},
        price_columns=(PriceColumn(column=2, price_type=PriceType.BASE),),
        name_from_above=True,
        sheet_category="Audio",
    )
    pipeline = PriceIntakePipeline(
        PriceFileReader(DocumentReader()), RecordingMapper(plan), CodeExtractor()
    )
    result = await pipeline.parse_workbook(WorkbookData("Price - List 23.12.26.xlsx", (sheet,)))
    [row] = result.rows
    assert (row.sku, row.price, row.stock_qty, row.category) == (
        "07292774525",
        Decimal(6500),
        114,
        "Audio",
    )


async def test_a_text_layout_hands_the_whole_sheet_to_the_model() -> None:
    sheet = RawSheet("Прайс", (("iPhone 15 128Gb Black 🇮🇳 53 050",),))
    mapper = RecordingMapper(SheetPlan(layout=SheetKind.TEXT))
    pipeline = PriceIntakePipeline(PriceFileReader(DocumentReader()), mapper, CodeExtractor())
    result = await pipeline.parse_workbook(WorkbookData("price 2026.xlsx", (sheet,)))

    assert mapper.seen == ["Прайс"]
    assert result.sheets[0].kind is SheetKind.TEXT
    assert len(result.rows) == 1
    assert result.rows[0].price == Decimal("53050")


async def test_model_block_answer_builds_a_plan_with_unknown_columns_omitted() -> None:
    sheet = RawSheet("Samsung", (HEADING, OFFER))
    answer: dict[str, object] = {
        "layout": "blocks",
        "header_row": None,
        "columns": {
            "name": None,
            "sku": None,
            "barcode": 0,
            "brand": None,
            "stock": 4,
            "region": 2,
            "delivery_date": 1,
            "category": None,
            "currency": None,
            "color": None,
            "storage": None,
            "supplier": None,
        },
        "price_columns": [{"column": 3, "price_type": "base", "currency": None}],
        "name_from_above": True,
        "sheet_brand": "Samsung",
        "sheet_category": None,
        "default_currency": "RUB",
    }

    class Client:
        async def complete_json(self, **kwargs: object) -> dict[str, object]:
            del kwargs
            return answer

    mapper = LlmSheetMapper(Client(), IntakeCache(None))
    outcome = await mapper.plan_for(sheet, None, SupplierContext("p.xlsx", "p", 2026))

    assert outcome.source == "llm"
    assert outcome.plan is not None
    assert outcome.plan.layout is SheetKind.BLOCKS
    assert outcome.plan.columns == {"barcode": 0, "stock": 4, "region": 2, "delivery_date": 1}
    assert outcome.plan.name_from_above


def test_numeric_barcode_and_merged_heading_parse_without_a_model() -> None:
    sheet = RawSheet("Marshall", (HEADING, ("07292774525", "21 Dec", "🎧", "6 550", 119)))
    assert classify_sheet(sheet) is SheetKind.BLOCKS
    outcome = parse_blocks(
        sheet,
        BlockContext(2026, PriceType.BASE, Availability.IN_STOCK, sheet_brand="Marshall"),
    )
    assert not outcome.quarantine
    row = outcome.rows[0]
    assert (row.brand, row.raw_name, row.sku) == (
        "Marshall",
        "Samsung Galaxy A06 4+ 64Gb Black",
        "07292774525",
    )
    assert (row.price, row.stock_qty) == (Decimal("6550"), 119)
