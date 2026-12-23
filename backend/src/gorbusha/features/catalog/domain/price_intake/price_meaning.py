"""What a lone price means: only what the document says, never a guess.

A sheet with a single price column rarely says whether the store pays that amount or sells
for it, and the model guesses. A purchase price read as a retail one
leaves the goods without a purchase price, so the store's markup no longer applies to them.
A lone price therefore keeps a specific meaning only when the file, the sheet or its text
names that meaning; otherwise it is `base`, and the reader of the list decides.
"""

from collections.abc import Iterable

from gorbusha.features.catalog.domain.price_intake.enums import PriceType
from gorbusha.features.catalog.domain.price_intake.headers import (
    HEADER_SCAN,
    PRICE_WORDS,
    says_meaning,
)
from gorbusha.features.catalog.domain.price_intake.sheet_plan import SheetPlan
from gorbusha.features.catalog.domain.price_intake.sheets import RawSheet, compact, text_of


def stated_meanings(texts: Iterable[str]) -> frozenset[PriceType]:
    """The price meanings these texts name."""
    keys = {key for text in texts if (key := compact(text))}
    return frozenset(
        kind for kind, stems in PRICE_WORDS if any(says_meaning(key, stems) for key in keys)
    )


def lone_price_type(price_type: PriceType, stated: frozenset[PriceType]) -> PriceType:
    """The meaning of the only price of a sheet or a line, given what its texts state."""
    return price_type if price_type in stated else PriceType.BASE


def with_stated_price(plan: SheetPlan, sheet: RawSheet, filename: str) -> SheetPlan:
    """The plan whose only price column carries a meaning the document states, or `base`."""
    if len(plan.price_columns) != 1:
        return plan
    (price,) = plan.price_columns
    if price.price_type is PriceType.BASE:
        return plan
    settled = lone_price_type(
        price.price_type, stated_meanings(_captions(sheet, price.column, filename))
    )
    if settled is price.price_type:
        return plan
    return plan.model_copy(
        update={"price_columns": (price.model_copy(update={"price_type": settled}),)}
    )


def _captions(sheet: RawSheet, column: int, filename: str) -> Iterable[str]:
    yield filename
    yield sheet.name
    rows = [row for _, row in sheet.filled_rows()]
    for row in rows[:HEADER_SCAN]:
        yield from sheet.values(row)
    for row in rows[HEADER_SCAN:]:
        if column < len(row):
            yield text_of(row[column])
