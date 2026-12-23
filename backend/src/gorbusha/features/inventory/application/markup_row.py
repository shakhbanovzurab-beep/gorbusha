"""The store's markup row as the domain sees it."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.inventory.domain.markup import MarkupKind, StoreMarkup
from gorbusha.features.inventory.infrastructure.records import StoreMarkup as StoreMarkupRecord


async def read_markup(session: AsyncSession, org_id: UUID) -> StoreMarkup | None:
    """The store's markup, or None before the first change."""
    row = await session.get(StoreMarkupRecord, org_id)
    if row is None:
        return None
    return StoreMarkup(MarkupKind(row.kind), row.value)
