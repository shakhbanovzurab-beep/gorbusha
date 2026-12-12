"""Building one canonical row from the parts every parser has already found."""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

from gorbusha.features.catalog.domain.price_intake.enums import Availability, PriceType
from gorbusha.features.catalog.domain.price_intake.models import CanonicalRow
from gorbusha.features.catalog.domain.price_intake.products import split_name
from gorbusha.features.catalog.domain.price_intake.sheets import clean_text


@dataclass(frozen=True, slots=True)
class RowSpec:
    """Everything a parser knows before the canonical row is normalized."""

    raw_name: str
    price: Decimal | None
    price_type: PriceType
    name: str | None = None
    brand: str | None = None
    sheet_name: str | None = None
    sku: str | None = None
    currency: str = "RUB"
    region: str | None = None
    stock_qty: int | None = None
    availability: Availability = Availability.IN_STOCK
    delivery_date: date | None = None
    category: str | None = None
    supplier: str | None = None
    raw_payload: dict[str, Any] = field(default_factory=dict)


def make_row(spec: RowSpec) -> CanonicalRow:
    """Normalize a name and assemble a validated canonical row."""
    product_name = clean_text(spec.name or spec.raw_name)
    if not product_name:
        raise ValueError("empty product name")
    parts = split_name(product_name, brand=spec.brand, sheet_name=spec.sheet_name, sku=spec.sku)
    resolved_brand = parts.brand or spec.brand
    stock_qty = None if spec.availability is Availability.PREORDER else spec.stock_qty
    payload = dict(spec.raw_payload)
    payload.setdefault("source_name", spec.raw_name)
    return CanonicalRow(
        brand=resolved_brand,
        model=parts.model,
        ram_gb=parts.ram_gb,
        storage_gb=parts.storage_gb,
        color=parts.color,
        sku=spec.sku,
        price=spec.price,
        currency=spec.currency or "RUB",
        price_type=spec.price_type,
        region=spec.region,
        stock_qty=stock_qty,
        availability=spec.availability,
        delivery_date=spec.delivery_date,
        category=(spec.category or "")[:120] or None,
        supplier=(spec.supplier or "")[:120] or None,
        raw_name=clean_text(spec.raw_name),
        raw_payload=payload,
    )
