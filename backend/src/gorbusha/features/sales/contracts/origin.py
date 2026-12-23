"""The slice a sale mirrors: the record a sale would otherwise be written from again."""

from typing import Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.keys import Cardinality, PortKey
from gorbusha.features.sales.contracts.prices import ProductPriceChange


class SaleOrigin(Protocol):
    """Follows what the store does with sales written from this slice's own records.

    Both calls run in the sale's transaction under the account's trade lock and name sales by
    `external_id`; an id of another origin is ignored.
    """

    async def sales_deleted(
        self, session: AsyncSession, org_id: UUID, external_ids: tuple[str, ...]
    ) -> None:
        """Delete the records behind deleted sales, so nothing can bring the sales back."""
        ...

    async def sales_repriced(
        self,
        session: AsyncSession,
        org_id: UUID,
        external_ids: tuple[str, ...],
        changes: tuple[ProductPriceChange, ...],
    ) -> None:
        """Give the records behind repriced sales the same prices."""
        ...


SALE_ORIGINS: PortKey[SaleOrigin] = PortKey("sales.origins", Cardinality.MANY)
