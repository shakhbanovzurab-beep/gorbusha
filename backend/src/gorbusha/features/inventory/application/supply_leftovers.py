"""The categories the broadcast itself used to create in a store's tree (ADR 0128).

Until 2026-12-24 a supplier's good without a category of the store created one of ten names.
Nothing records which of today's categories came that way, so nothing is removed silently: the
store sees the candidates and deletes the ones it does not need.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.inventory.application.category_tree import key_of
from gorbusha.features.inventory.application.supply_filing import read_tree
from gorbusha.features.inventory.domain.products import AssortmentItem
from gorbusha.features.inventory.infrastructure.records import StoreProduct

CREATED_NAMES: Final = frozenset(
    key_of(name)
    for name in (
        "Смартфоны",
        "Ноутбуки",
        "Часы и браслеты",
        "Планшеты",
        "Очки",
        "Аудио",
        "Десктопы",
        "Аксессуары",
        "VR-гарнитуры",
        "Умный дом",
    )
)


@dataclass(frozen=True, slots=True)
class Leftover:
    """A category that may be the broadcast's own and holds none of the store's goods."""

    id: UUID
    name: str
    goods: int


async def leftovers(
    session: AsyncSession, org_id: UUID, items: Sequence[AssortmentItem]
) -> tuple[Leftover, ...]:
    """The candidates to delete; none when the store has no categories of its own."""
    tree = await read_tree(session, org_id)
    parents = {item.parent_id for item in tree}
    suspects = [
        item
        for item in tree
        if key_of(item.name) in CREATED_NAMES and item.parent_id is None and item.id not in parents
    ]
    if not suspects or len(suspects) == len(tree):
        return ()
    used = set(
        await session.scalars(
            select(func.lower(func.trim(StoreProduct.category)))
            .where(StoreProduct.org_id == org_id, StoreProduct.category != "")
            .distinct()
        )
    )
    counts: dict[str, int] = {}
    for item in items:
        key = key_of(item.category)
        counts[key] = counts.get(key, 0) + 1
    return tuple(
        Leftover(item.id, item.name, counts.get(key_of(item.name), 0))
        for item in suspects
        if key_of(item.name) not in used
    )
