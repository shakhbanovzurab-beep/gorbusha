"""Writing the frozen new values of many goods in one pass over the store's rows."""

from collections.abc import Mapping, Sequence
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.ids import new_id
from gorbusha.features.inventory.infrastructure.records import StoreProduct


async def write_frozen_goods(
    session: AsyncSession, org_id: UUID, entries: Sequence[Mapping[str, object]], now: datetime
) -> tuple[int, int]:
    """Set each entry's `category` and `retail_price`; how many goods were found and changed.

    An entry names a good by its `row`, or a bought one by its `product_id`: a bought good
    without settings of its own gets them. A value the entry lacks stays as it is.
    """
    products = list(
        await session.scalars(select(StoreProduct).where(StoreProduct.org_id == org_id))
    )
    by_id = {row.id: row for row in products}
    by_product = {row.product_id: row for row in products if row.product_id is not None}
    found = changed = 0
    for entry in entries:
        raw_row, raw_product = entry.get("row"), entry.get("product_id")
        product = by_id.get(UUID(str(raw_row))) if raw_row else None
        product_id = UUID(str(raw_product)) if raw_product else None
        if product is None and product_id is not None:
            product = by_product.get(product_id)
        if product is None and product_id is not None:
            product = _settings_row(org_id, product_id, now)
            session.add(product)
            by_product[product_id] = product
        if product is None:
            continue
        found += 1
        if _write_values(product, entry):
            product.updated_at = now
            changed += 1
    await session.flush()
    return found, changed


def _write_values(product: StoreProduct, entry: Mapping[str, object]) -> bool:
    before = (product.category, product.retail_price)
    category, price = entry.get("category"), entry.get("retail_price")
    if category is not None:
        product.category = str(category)
    if price is not None:
        product.retail_price = Decimal(str(price))
    return (product.category, product.retail_price) != before


def _settings_row(org_id: UUID, product_id: UUID, now: datetime) -> StoreProduct:
    return StoreProduct(
        id=new_id(), org_id=org_id, product_id=product_id, sku=None, name=None,
        supplier_name=None, category="", purchase_price=None, retail_price=None,
        stock_adjustment=0, manual=False, created_at=now, updated_at=now,
    )  # fmt: skip
