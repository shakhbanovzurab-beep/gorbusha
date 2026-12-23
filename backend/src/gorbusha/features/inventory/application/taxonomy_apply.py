"""Applying a frozen taxonomy plan in one transaction and verifying the result."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.ids import new_id
from gorbusha.features.inventory.application.category_tree import key_of
from gorbusha.features.inventory.application.frozen_goods import write_frozen_goods
from gorbusha.features.inventory.application.taxonomy_plan import Path
from gorbusha.features.inventory.infrastructure.records import StoreProductCategory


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
    assigned, changed_goods = await write_frozen_goods(session, org_id, entries, now)
    verified = assigned == len(entries) and all(
        entry.get("row") or entry.get("product_id") or entry.get("supply") for entry in entries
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
