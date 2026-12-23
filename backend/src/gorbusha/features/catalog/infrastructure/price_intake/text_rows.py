"""Turning one model item into a canonical row of the line it was read from."""

from dataclasses import replace
from decimal import Decimal
from typing import Any

from gorbusha.features.catalog.domain.price_intake.compose import RowSpec, make_row
from gorbusha.features.catalog.domain.price_intake.enums import Availability, PriceType
from gorbusha.features.catalog.domain.price_intake.models import CanonicalRow
from gorbusha.features.catalog.domain.price_intake.price_meaning import lone_price_type
from gorbusha.features.catalog.infrastructure.price_intake.text_schema import ExtractedOffer


def items_of(answer: dict[str, Any]) -> dict[int, ExtractedOffer]:
    """Validate the answer's items one by one; one bad item does not drop the batch."""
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


def rows_of(
    item: ExtractedOffer, line: str, sheet: str, stated: frozenset[PriceType], *, preorder: bool
) -> tuple[CanonicalRow, ...]:
    """The model's reading as canonical rows, one per price the line states.

    A line's only price means what the document's texts state, not what the model guessed. A
    file named as a pre-order list makes every offer a pre-order, whatever a line says.
    """
    availability = Availability.PREORDER if preorder else item.availability
    stock = None if availability is Availability.PREORDER else item.stock_qty
    lone = len(item.prices) == 1

    def meaning(read: PriceType) -> PriceType:
        return lone_price_type(read, stated) if lone else read

    prices: list[tuple[Decimal | None, PriceType, str]] = [
        (
            price.amount,
            PriceType.PREORDER if preorder else meaning(price.price_type),
            price.currency,
        )
        for price in item.prices
    ] or [(None, PriceType.PREORDER if preorder else PriceType.BASE, "RUB")]
    spec = RowSpec(
        raw_name=item.name,
        price=None,
        price_type=PriceType.BASE,
        brand=item.brand,
        sheet_name=sheet,
        sku=item.sku,
        region=item.region,
        stock_qty=stock,
        availability=availability,
        delivery_date=item.delivery_date,
        category=item.category,
        supplier=item.supplier,
        raw_payload={
            "source_sheet": sheet,
            "source_row": item.row,
            "line": line[:1000],
            "extraction": "llm",
        },
    )
    rows: list[CanonicalRow] = []
    for amount, price_type, currency in prices:
        try:
            made = make_row(replace(spec, price=amount, price_type=price_type, currency=currency))
        except ValueError:
            continue
        rows.append(_fill_missing(made, item))
    return tuple(rows)


def _fill_missing(row: CanonicalRow, item: ExtractedOffer) -> CanonicalRow:
    updates: dict[str, object] = {}
    if row.storage_gb is None and item.storage_gb is not None and item.storage_gb <= 8192:
        updates["storage_gb"] = item.storage_gb
    if row.ram_gb is None and item.ram_gb is not None:
        updates["ram_gb"] = item.ram_gb
    if row.color is None and item.color is not None:
        updates["color"] = item.color
    return row.model_copy(update=updates) if updates else row
