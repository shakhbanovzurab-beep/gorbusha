"""The supplier's offers by country, and the one the open catalogue sells first."""

from collections.abc import Sequence
from decimal import Decimal
from typing import NamedTuple
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.catalog.infrastructure.records import CatalogProduct, ProductOffer


class CountryOffer(NamedTuple):
    """One offer of a product from a country."""

    country: str
    price: Decimal
    currency: str
    stock: int | None
    sku: str | None
    vendor_id: UUID


async def country_offers(
    session: AsyncSession, org_id: UUID, product_ids: Sequence[UUID]
) -> tuple[dict[UUID, tuple[str, ...]], dict[UUID, CountryOffer]]:
    """Every country of these products and the best in-stock offer of each product."""
    wanted = list(dict.fromkeys(product_ids))
    if not wanted:
        return {}, {}
    rows = await session.execute(
        select(
            ProductOffer.product_id,
            ProductOffer.place_code,
            ProductOffer.price,
            ProductOffer.currency,
            ProductOffer.stock,
            ProductOffer.sku,
            ProductOffer.vendor_id,
        )
        .where(
            ProductOffer.org_id == org_id,
            ProductOffer.product_id.in_(wanted),
            ProductOffer.place_kind == "country",
            ProductOffer.place_code.is_not(None),
        )
        .order_by(
            ProductOffer.product_id,
            (ProductOffer.stock > 0).desc(),
            ProductOffer.price,
            ProductOffer.id,
        )
    )
    codes: dict[UUID, dict[str, None]] = {}
    best: dict[UUID, CountryOffer] = {}
    for product_id, code, price, currency, stock, sku, vendor_id in rows:
        if code is None:
            continue
        codes.setdefault(product_id, {})[code] = None
        best.setdefault(product_id, CountryOffer(code, price, currency, stock, sku, vendor_id))
    return {key: tuple(values) for key, values in codes.items()}, best


async def chosen_offer(
    session: AsyncSession, product: CatalogProduct, country: str, price_list_id: UUID | None
) -> CountryOffer | None:
    """The product's offer from one country: of the chosen price list, else the best one."""
    chosen = price_list_id or _preferred_list(product, country)
    conditions = [
        ProductOffer.org_id == product.org_id,
        ProductOffer.product_id == product.id,
        ProductOffer.place_kind == "country",
        ProductOffer.place_code == country,
    ]
    if chosen is not None:
        conditions.append(ProductOffer.price_list_id == chosen)
    row = (
        await session.execute(
            select(
                ProductOffer.price,
                ProductOffer.currency,
                ProductOffer.stock,
                ProductOffer.sku,
                ProductOffer.vendor_id,
            )
            .where(*conditions)
            .order_by((ProductOffer.stock > 0).desc(), ProductOffer.price, ProductOffer.id)
            .limit(1)
        )
    ).one_or_none()
    return None if row is None else CountryOffer(country, *row)


def _preferred_list(product: CatalogProduct, country: str) -> UUID | None:
    """The price list the supplier prefers for the country, when it still reads as an id."""
    raw = product.country_preferences.get(country)
    if not raw:
        return None
    try:
        return UUID(str(raw))
    except ValueError:
        return None
