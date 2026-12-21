"""Recalculating a retail price from a purchase price and notifying price listeners."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.markup import read_markup
from gorbusha.features.inventory.contracts.prices import (
    STORE_PRICE_LISTENER,
    ProductPriceChange,
)
from gorbusha.features.inventory.domain.products import StoreMarkup, price_with_markup
from gorbusha.features.inventory.infrastructure.records import StoreProduct


def repriced_retail(
    purchase: Decimal | None, markup: StoreMarkup | None, fallback: Decimal | None
) -> Decimal | None:
    """The new retail price when the purchase price changed and a markup is set."""
    if purchase is not None and markup is not None:
        return price_with_markup(purchase, markup)
    return fallback


async def recalculate_retail(
    session: AsyncSession,
    org_id: UUID,
    row: StoreProduct,
    old_purchase: Decimal | None,
) -> ProductPriceChange | None:
    """Recalculate a manual item's retail price after its purchase price changed."""
    if not row.manual or row.purchase_price == old_purchase:
        return None
    markup = await read_markup(session, org_id)
    row.retail_price = repriced_retail(row.purchase_price, markup, row.retail_price)
    return price_change_of(row)


def price_change_of(row: StoreProduct) -> ProductPriceChange | None:
    """The change to announce for a saved product row, when it has a SKU and retail price."""
    sku = (row.sku or "").strip()
    if not sku or row.retail_price is None:
        return None
    return ProductPriceChange(
        sku=sku,
        purchase_price=row.purchase_price or Decimal("0"),
        retail_price=row.retail_price,
    )


async def notify_price_changes(
    ports: PortDirectory, org_id: UUID, changes: list[ProductPriceChange]
) -> None:
    """Tell the bound listener about committed price changes; direct tests may omit it."""
    if not changes:
        return
    try:
        listener = ports.get(STORE_PRICE_LISTENER)
    except LookupError:
        return
    await listener.product_prices_changed(org_id, tuple(changes))
