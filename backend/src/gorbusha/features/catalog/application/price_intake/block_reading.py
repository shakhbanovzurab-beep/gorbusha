"""Reading a block sheet: by the model's column plan, or by the code where it reads more prices.

A plan is made from the first rows and kept for every later file of the same structure. One
that points at the wrong column loses the price of every line it covers, and the lines go
with it. The code recognises an offer line without a plan, so the two readings are compared
by the lines that got a price, as the plans of a table are.
"""

from collections.abc import Iterable

from gorbusha.features.catalog.domain.price_intake.blocks import (
    BlockContext,
    BlockOutcome,
    parse_blocks,
)
from gorbusha.features.catalog.domain.price_intake.blocks_plan import (
    PlannedBlockContext,
    PlannedBlockOutcome,
    parse_planned_blocks,
)
from gorbusha.features.catalog.domain.price_intake.models import CanonicalRow
from gorbusha.features.catalog.domain.price_intake.sheet_plan import SheetPlan
from gorbusha.features.catalog.domain.price_intake.sheets import RawSheet


def read_blocks(
    sheet: RawSheet, plan: SheetPlan, context: PlannedBlockContext
) -> PlannedBlockOutcome | BlockOutcome:
    """The planned reading, unless the code finds a price on more lines of the sheet."""
    planned = parse_planned_blocks(sheet, plan, context)
    by_code = parse_blocks(
        sheet,
        BlockContext(
            default_year=context.default_year,
            price_type=context.price_type,
            availability=context.availability,
            sheet_brand=plan.sheet_brand or context.sheet_brand,
        ),
    )
    if _priced(by_code.rows) <= _priced(planned.rows):
        return planned
    category = plan.sheet_category
    rows = tuple(
        row if row.category or not category else row.model_copy(update={"category": category})
        for row in by_code.rows
    )
    return BlockOutcome(rows, by_code.quarantine)


def _priced(rows: Iterable[CanonicalRow]) -> int:
    return len({row.raw_payload.get("source_row") for row in rows if row.price is not None})
