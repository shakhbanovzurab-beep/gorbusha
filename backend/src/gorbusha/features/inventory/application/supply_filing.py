"""Reading what the suppliers' goods are filed by in one store (ADR 0128)."""

import asyncio
import hashlib
from collections import OrderedDict
from collections.abc import Sequence
from typing import Final
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.catalog.contracts.supply import SupplyGoods
from gorbusha.features.inventory.application.category_tree import CategoryNode
from gorbusha.features.inventory.domain.filing import Filing
from gorbusha.features.inventory.domain.placement import Shelves
from gorbusha.features.inventory.infrastructure.records import StoreProductCategory
from gorbusha.features.inventory.infrastructure.supply_records import (
    StoreSupplyRule,
    StoreSupplyVerdict,
)

# Сколько деревьев процесс помнит вместе с раскладкой по ним всего рынка.
REMEMBERED: Final = 32
type _TreeKey = tuple[tuple[CategoryNode, ...], frozenset[str]]


class ShelvesMemory:
    """The latest trees with the goods already placed in them.

    A showcase is read many times between two changes of its tree, and placing the whole
    market in a tree costs a tenth of a second of the processor. The tree itself is the key:
    a renamed or a moved category is another tree, so nothing here has to be invalidated.
    """

    def __init__(self, size: int = REMEMBERED) -> None:
        self._size = size
        self._known: OrderedDict[_TreeKey, Shelves] = OrderedDict()

    async def shelves(self, tree: tuple[CategoryNode, ...], market: SupplyGoods) -> Shelves:
        """The tree with every good of the market placed."""
        key = (tree, market.vocabulary)
        found = self._known.get(key)
        if found is None:
            found = Shelves(tree, market.vocabulary)
        # Новые модели того же рынка дозаполняются, остальные уже посчитаны.
        await asyncio.to_thread(found.place_all, tuple(market.traits.values()))
        self._known[key] = found
        self._known.move_to_end(key)
        while len(self._known) > self._size:
            self._known.popitem(last=False)
        return found


_MEMORY: Final = ShelvesMemory()


async def read_filing(session: AsyncSession, org_id: UUID, market: SupplyGoods) -> Filing:
    """The store's tree, its rules and the model's answers over the current market."""
    tree = await read_tree(session, org_id)
    rules = await session.execute(
        select(StoreSupplyRule.subject, StoreSupplyRule.category_id).where(
            StoreSupplyRule.org_id == org_id
        )
    )
    verdicts = await session.execute(
        select(StoreSupplyVerdict.model, StoreSupplyVerdict.category_id).where(
            StoreSupplyVerdict.org_id == org_id
        )
    )
    return Filing(
        shelves=await _MEMORY.shelves(tree, market),
        goods=market.traits,
        rules={subject: category_id for subject, category_id in rules},
        verdicts={model: category_id for model, category_id in verdicts},
    )


async def read_tree(session: AsyncSession, org_id: UUID) -> tuple[CategoryNode, ...]:
    """The store's categories in a stable order, without counts."""
    rows = await session.execute(
        select(StoreProductCategory.id, StoreProductCategory.name, StoreProductCategory.parent_id)
        .where(StoreProductCategory.org_id == org_id)
        .order_by(StoreProductCategory.id)
    )
    return tuple(CategoryNode(*row) for row in rows)


def basis_of(tree: Sequence[CategoryNode], models: str = "") -> str:
    """The fingerprint of a tree, and of the market's models when they are named."""
    text = "\n".join(f"{item.id}|{item.parent_id}|{item.name}" for item in tree)
    return hashlib.sha256(f"{text}\n{models}".encode()).hexdigest()[:32]
