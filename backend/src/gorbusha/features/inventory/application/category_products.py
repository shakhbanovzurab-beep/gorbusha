"""Which stored product rows belong to the store's visible assortment by category."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.assortment_read import read_assortment
from gorbusha.features.inventory.application.category_tree import key_of
from gorbusha.features.inventory.application.supply_read import read_supply_settings
from gorbusha.features.inventory.domain.products import AssortmentItem, visible_in_assortment
from gorbusha.features.inventory.infrastructure.records import StoreProduct
from gorbusha.features.orders.contracts.inventory import STORE_PURCHASES, PurchaseLine


@dataclass(frozen=True, slots=True)
class CategoryProduct:
    """A settings or manual row with only the fields categories need."""

    row_id: UUID
    product_id: UUID | None
    category: str
    manual: bool
    hidden_at: datetime | None


async def load_category_products(
    session: AsyncSession, org_id: UUID
) -> tuple[CategoryProduct, ...]:
    """Every product row of the store with its category and visibility fields."""
    rows = (
        await session.execute(
            select(
                StoreProduct.id,
                StoreProduct.product_id,
                StoreProduct.category,
                StoreProduct.manual,
                StoreProduct.hidden_at,
            ).where(StoreProduct.org_id == org_id)
        )
    ).all()
    return tuple(
        CategoryProduct(row.id, row.product_id, row.category, row.manual, row.hidden_at)
        for row in rows
    )


def visible_products(
    products: Sequence[CategoryProduct], purchases: Sequence[PurchaseLine]
) -> tuple[CategoryProduct, ...]:
    """The rows the store's assortment shows: manual items and delivered purchases."""
    delivered: dict[UUID, datetime] = {}
    for line in purchases:
        known = delivered.get(line.product_id)
        if known is None or known < line.delivered_at:
            delivered[line.product_id] = line.delivered_at
    visible: list[CategoryProduct] = []
    for product in products:
        delivered_at = None if product.product_id is None else delivered.get(product.product_id)
        if visible_in_assortment(
            manual=product.manual, hidden_at=product.hidden_at, delivered_at=delivered_at
        ):
            visible.append(product)
    return tuple(visible)


async def count_categories(
    session: AsyncSession, ports: PortDirectory, org_id: UUID
) -> tuple[dict[str, int], dict[str, str]]:
    """The categories of everything the showcase holds, the suppliers' goods included."""
    if (await read_supply_settings(session, org_id)).enabled:
        return category_counts(await read_assortment(session, ports, org_id))
    products = await load_category_products(session, org_id)
    purchases = await ports.get(STORE_PURCHASES).delivered_lines(session, org_id)
    return category_counts(visible_products(products, purchases))


def category_counts(
    products: Sequence[CategoryProduct] | Sequence[AssortmentItem],
) -> tuple[dict[str, int], dict[str, str]]:
    """The count and display spelling of every non-empty category of visible goods."""
    counts: dict[str, int] = {}
    display: dict[str, str] = {}
    for product in products:
        name = product.category.strip()
        if not name:
            continue
        key = key_of(name)
        counts[key] = counts.get(key, 0) + 1
        display.setdefault(key, name)
    return counts, display
