"""The slice a sale mirrors: the record a sale would otherwise be written from again."""

from typing import Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.keys import Cardinality, PortKey
from gorbusha.features.sales.contracts.prices import ProductPriceChange
from gorbusha.features.sales.domain.sales import SaleLine


class SaleOrigin(Protocol):
    """Follows what the store does with sales written from this slice's own records.

    Every call runs in the sale's transaction under the account's trade lock and names sales by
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

    async def sale_edited(
        self, session: AsyncSession, org_id: UUID, external_id: str, lines: tuple[SaleLine, ...]
    ) -> None:
        """Give the record behind an edited sale the same lines and tell its buyer."""
        ...


SALE_ORIGINS: PortKey[SaleOrigin] = PortKey("sales.origins", Cardinality.MANY)
