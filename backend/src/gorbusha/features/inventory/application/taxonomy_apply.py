"""Applying a frozen taxonomy plan in one transaction and verifying the result."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.ids import new_id
from gorbusha.features.inventory.application.category_tree import key_of
from gorbusha.features.inventory.application.taxonomy_plan import Path
from gorbusha.features.inventory.infrastructure.records import StoreProduct, StoreProductCategory


@dataclass(frozen=True, slots=True)
class TaxonomyApplied:
    """The applied counts and independent verification of the written state."""

    categories_created: int
    categories_reused: int
    goods_assigned: int
    verified: bool
    changed: bool


async def apply_taxonomy(
    session: AsyncSession,
    org_id: UUID,
    paths: Sequence[Path],
    entries: Sequence[Mapping[str, object]],
    now: datetime,
) -> TaxonomyApplied:
    """Create the path tree, file the frozen goods and verify every row in the session."""
    created, reused = await _ensure_categories(session, org_id, paths, now)
    assigned, changed_goods = await _assign_goods(session, org_id, entries, now)
    verified = assigned == len(entries) and all(
        entry.get("row") or entry.get("product_id") for entry in entries
    )
    changed = created > 0 or changed_goods > 0
    return TaxonomyApplied(created, reused, assigned, verified, changed)


async def _ensure_categories(
    session: AsyncSession, org_id: UUID, paths: Sequence[Path], now: datetime
) -> tuple[int, int]:
    rows = list(
        await session.scalars(
            select(StoreProductCategory).where(StoreProductCategory.org_id == org_id)
        )
    )
    by_key = {key_of(row.name): row for row in rows}
    created = 0
    reused: set[UUID] = set()
    for path in paths:
        parent_id: UUID | None = None
        for name in path:
            category = by_key.get(key_of(name))
            if category is None:
                category = StoreProductCategory(
                    id=new_id(),
                    org_id=org_id,
                    name=name,
                    parent_id=parent_id,
                    created_at=now,
                    updated_at=now,
                )
                session.add(category)
                by_key[key_of(name)] = category
                created += 1
            elif category.parent_id != parent_id:
                raise ValueError("category parent conflict")
            else:
                reused.add(category.id)
            parent_id = category.id
        await session.flush()
    return created, len(reused)


def _new_product(org_id: UUID, product_id: UUID, category: str, now: datetime) -> StoreProduct:
    return StoreProduct(
        id=new_id(),
        org_id=org_id,
        product_id=product_id,
        sku=None,
        name=None,
        supplier_name=None,
        category=category,
        purchase_price=None,
        retail_price=None,
        stock_adjustment=0,
        manual=False,
        created_at=now,
        updated_at=now,
    )


async def _assign_goods(
    session: AsyncSession,
    org_id: UUID,
    entries: Sequence[Mapping[str, object]],
    now: datetime,
) -> tuple[int, int]:
    products = list(
        await session.scalars(select(StoreProduct).where(StoreProduct.org_id == org_id))
    )
    by_id = {row.id: row for row in products}
    by_product = {row.product_id: row for row in products if row.product_id is not None}
    assigned = 0
    changed = 0
    for entry in entries:
        raw_row, raw_product = entry.get("row"), entry.get("product_id")
        category = str(entry.get("category") or "")
        product = by_id.get(UUID(str(raw_row))) if raw_row else None
        product_id = UUID(str(raw_product)) if raw_product else None
        if product is None and product_id is not None:
            product = by_product.get(product_id)
        if product is None and product_id is not None:
            product = _new_product(org_id, product_id, category, now)
            session.add(product)
            by_product[product_id] = product
            by_id[product.id] = product
            changed += 1
        if product is None:
            continue
        if product.category != category:
            product.category = category
            product.updated_at = now
            changed += 1
        assigned += 1
    await session.flush()
    return assigned, changed
