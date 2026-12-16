"""Loading a store's category tree from the database for scope checks."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.inventory.application.category_tree import CategoryNode, subtree_keys
from gorbusha.features.inventory.infrastructure.records import StoreProductCategory


async def category_nodes(session: AsyncSession, org_id: UUID) -> tuple[CategoryNode, ...]:
    """Every stored category of the store as tree nodes without product counts."""
    rows = list(
        await session.scalars(
            select(StoreProductCategory).where(StoreProductCategory.org_id == org_id)
        )
    )
    return tuple(CategoryNode(row.id, row.name, row.parent_id) for row in rows)


async def category_scope(session: AsyncSession, org_id: UUID, name: str) -> frozenset[str]:
    """Case-insensitive names of a category and its subcategories."""
    return subtree_keys(await category_nodes(session, org_id), name)
