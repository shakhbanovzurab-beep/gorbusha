"""A lone price keeps a meaning only when the document states it."""

from decimal import Decimal

import pytest

from gorbusha.core.documents.extraction import DocumentReader
from gorbusha.features.catalog.application.price_intake.pipeline import PriceIntakePipeline
from gorbusha.features.catalog.domain.price_intake.enums import PriceType, SheetKind
from gorbusha.features.catalog.domain.price_intake.headers import PriceColumn
from gorbusha.features.catalog.domain.price_intake.ports import (
    MappingOutcome,
    SupplierContext,
)
from gorbusha.features.catalog.domain.price_intake.price_meaning import (
    lone_price_type,
    stated_meanings,
    with_stated_price,
)
from gorbusha.features.catalog.domain.price_intake.sheet_plan import SheetPlan
from gorbusha.features.catalog.domain.price_intake.sheets import RawSheet, WorkbookData
from gorbusha.features.catalog.infrastructure.price_intake.files import PriceFileReader

HEADING = ("Samsung Galaxy A06 4+ 64Gb Black",) * 3
OFFER = ("38732288117", "🇹🇭 TH", "11 300")


def plan(*meanings: PriceType) -> SheetPlan:
    return SheetPlan(
        layout=SheetKind.BLOCKS,
        columns={"sku": 0, "region": 1},
        price_columns=tuple(
            PriceColumn(column=2 + index, price_type=meaning)
            for index, meaning in enumerate(meanings)
        ),
        name_from_above=True,
    )


class Mapper:
    """A model, or its cache, that calls the unlabelled price a retail one."""

    async def plan_for(
        self, sheet: RawSheet, heuristic: object, context: SupplierContext
    ) -> MappingOutcome:
        del sheet, heuristic, context
        return MappingOutcome(plan(PriceType.RETAIL), "cache")


@pytest.mark.parametrize(
    ("filename", "sheet", "first", "expected"),
    [
        ("Price 21.12.xlsx", "Samsung", (), PriceType.BASE),
        ("Розничный прайс.xlsx", "Samsung", (), PriceType.RETAIL),
        ("Price.xlsx", "Розница", (), PriceType.RETAIL),
        ("Price.xlsx", "Samsung", ("", "", "РРЦ, руб"), PriceType.RETAIL),
        ("Price.xlsx", "Samsung", ("", "", "Опт"), PriceType.BASE),
    ],
)
def test_a_guessed_meaning_of_the_only_price_needs_the_document_behind_it(
    filename: str, sheet: str, first: tuple[str, ...], expected: PriceType
) -> None:
    rows = (first, HEADING, OFFER) if first else (HEADING, OFFER)
    settled = with_stated_price(plan(PriceType.RETAIL), RawSheet(sheet, rows), filename)
    assert settled.price_columns[0].price_type is expected


def test_several_price_columns_keep_the_meanings_the_model_told_apart() -> None:
    two = plan(PriceType.PURCHASE, PriceType.RETAIL)
    assert with_stated_price(two, RawSheet("Samsung", (HEADING, OFFER)), "Price.xlsx") == two


def test_a_lone_price_of_a_line_means_what_the_texts_say() -> None:
    stated = stated_meanings(("Закупочные цены", "Dyson V15 45000"))
    assert stated == {PriceType.PURCHASE}
    assert lone_price_type(PriceType.PURCHASE, stated) is PriceType.PURCHASE
    assert lone_price_type(PriceType.RETAIL, stated) is PriceType.BASE


async def test_a_cached_retail_guess_is_read_as_the_base_price() -> None:
    pipeline = PriceIntakePipeline(PriceFileReader(DocumentReader()), Mapper(), None)
    book = WorkbookData("Price 21.12.xlsx", (RawSheet("Samsung", (HEADING, OFFER)),))

    (row,) = (await pipeline.parse_workbook(book)).rows

    assert (row.price, row.price_type) == (Decimal(11300), PriceType.BASE)
