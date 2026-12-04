"""Turning one model item into a canonical row, merged with the deterministic parse."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from gorbusha.features.catalog.application.price_intake.contracts import SupplierContext
from gorbusha.features.catalog.domain.price_intake.compose import RowSpec, make_row
from gorbusha.features.catalog.domain.price_intake.enums import Availability, PriceType
from gorbusha.features.catalog.domain.price_intake.inline import parse_inline_line
from gorbusha.features.catalog.domain.price_intake.models import CanonicalRow
from gorbusha.features.catalog.domain.price_intake.sheets import RawSheet
from gorbusha.features.catalog.infrastructure.price_intake.text_schema import ExtractedOffer

PREORDER_WORDS = ("предзаказ", "preorder")


@dataclass(frozen=True, slots=True)
class _RowValues:
    """The fields merged from the model answer and the deterministic line parse."""

    name: str
    region: str | None
    sku: str | None
    price: Decimal
    delivery: date | None


def items_of(answer: dict[str, Any]) -> dict[int, ExtractedOffer]:
    """Validate the answer's items individually; one bad item does not drop the batch."""
    raw_items = answer.get("items")
    if not isinstance(raw_items, list):
        return {}
    items: dict[int, ExtractedOffer] = {}
    for raw in raw_items:
        try:
            item = ExtractedOffer.model_validate(raw)
        except ValueError:
            continue
        items.setdefault(item.row, item)
    return items


def row_of(
    item: ExtractedOffer, line: str, sheet: RawSheet, context: SupplierContext
) -> CanonicalRow | None:
    """Trust the model's reading, but take storage and colour from the deterministic parse.

    The model is good at finding the offer and its brand; the code is exact about `128GB`
    and `Blue`. Combining both keeps the canonical row complete without a second call.
    """
    values = _values_of(item, line, context)
    preorder = _is_preorder(context)
    try:
        row = make_row(
            RowSpec(
                raw_name=line,
                name=values.name,
                brand=item.brand,
                sheet_name=sheet.name,
                sku=values.sku,
                price=values.price,
                price_type=PriceType.PREORDER if preorder else PriceType.RETAIL,
                currency=item.currency,
                region=values.region,
                stock_qty=item.stock_qty,
                availability=Availability.PREORDER if preorder else item.availability,
                delivery_date=values.delivery,
                raw_payload={
                    "source_sheet": sheet.name,
                    "source_row": item.row,
                    "line": line,
                    "extraction": "llm",
                },
            )
        )
    except ValueError:
        return None
    return _fill_missing(row, item)


def _values_of(item: ExtractedOffer, line: str, context: SupplierContext) -> _RowValues:
    parsed = parse_inline_line(line, context.default_year)
    if parsed is None:
        return _RowValues(item.name, item.region, item.sku, item.price, item.delivery_date)
    region = parsed.region.code if parsed.region is not None else None
    return _RowValues(
        name=parsed.name,
        region=item.region or region,
        sku=item.sku or parsed.sku,
        price=parsed.price,
        delivery=item.delivery_date or parsed.delivery_date,
    )


def _fill_missing(row: CanonicalRow, item: ExtractedOffer) -> CanonicalRow:
    updates: dict[str, object] = {}
    if row.storage_gb is None and item.storage_gb is not None:
        updates["storage_gb"] = item.storage_gb
    if row.ram_gb is None and item.ram_gb is not None:
        updates["ram_gb"] = item.ram_gb
    if row.color is None and item.color is not None:
        updates["color"] = item.color
    return row.model_copy(update=updates) if updates else row


def _is_preorder(context: SupplierContext) -> bool:
    lowered = context.filename.casefold()
    return any(word in lowered for word in PREORDER_WORDS)
