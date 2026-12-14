"""One offer's values as the supplier's Excel-like sheet edits them, every column of the line."""

from decimal import Decimal
from http import HTTPStatus
from typing import Final
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.catalog.infrastructure.records import ProductOffer, Vendor

OFFER_FIELDS: Final = frozenset({"country", "vendor_id", "price", "stock", "sku"})
SKU_MAX: Final = 120


async def apply_offer_changes(
    session: AsyncSession, org_id: UUID, offer: ProductOffer, changes: dict[str, object]
) -> None:
    """Write the changed values; an invalid one refuses the whole edit."""
    if "country" in changes:
        _place(offer, changes["country"])
    if "vendor_id" in changes:
        offer.vendor_id = await _vendor(session, org_id, changes["vendor_id"])
    if "price" in changes:
        offer.price = _price(changes["price"])
    if "stock" in changes:
        offer.stock = _stock(changes["stock"])
    if "sku" in changes:
        raw = changes["sku"]
        sku = "" if raw is None else str(raw).strip()
        if len(sku) > SKU_MAX:
            raise AppError("product_text_too_long", HTTPStatus.UNPROCESSABLE_CONTENT)
        offer.sku = sku or None


def _place(offer: ProductOffer, raw: object) -> None:
    country = "" if raw is None else str(raw).strip().upper()
    if country == "":
        offer.place_kind = offer.place_code = offer.place_emoji = None
    elif len(country) == 2 and country.isalpha():
        offer.place_kind, offer.place_code, offer.place_emoji = "country", country, None
    else:
        raise AppError("country_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)


async def _vendor(session: AsyncSession, org_id: UUID, raw: object) -> UUID:
    try:
        vendor_id = UUID(str(raw))
    except ValueError as error:
        raise AppError("vendor_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error
    vendor = await session.scalar(
        select(Vendor.id).where(Vendor.org_id == org_id, Vendor.id == vendor_id)
    )
    if vendor is None:
        raise AppError("vendor_not_found", HTTPStatus.NOT_FOUND)
    return vendor


def _price(raw: object) -> Decimal:
    try:
        amount = Decimal(str(raw)).quantize(Decimal("0.01"))
    except (ArithmeticError, ValueError) as error:
        raise AppError("product_money_invalid", HTTPStatus.UNPROCESSABLE_CONTENT) from error
    if amount <= 0:
        raise AppError("product_money_invalid", HTTPStatus.UNPROCESSABLE_CONTENT)
    return amount


def _stock(raw: object) -> int | None:
    if raw is None:
        return None
    try:
        amount = int(str(raw))
    except ValueError as error:
        raise AppError("product_stock_invalid", HTTPStatus.UNPROCESSABLE_CONTENT) from error
    if amount < 0:
        raise AppError("product_stock_invalid", HTTPStatus.UNPROCESSABLE_CONTENT)
    return amount
