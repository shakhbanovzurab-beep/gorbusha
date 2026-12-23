"""Rebuilding market listings after a markup change (G1.4)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.application.listing_rebuild import lock_catalogue, recompute_listings
from gorbusha.features.catalog.application.tasks import RecomputePayload
from gorbusha.features.catalog.infrastructure.records import CatalogProduct, ProductOffer

BATCH = 500


@dataclass(frozen=True, slots=True)
class RecomputeListings:
    """Applies one markup scope to the listings in batches."""

    transactions: Transactions
    outbox: EventOutbox | None = None

    async def run(self, payload: RecomputePayload) -> None:
        """Rebuild the affected products; an unknown scope or product changes nothing."""
        org_id = payload.org_id
        if org_id is None:
            return
        async with self.transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            ids = await _product_ids(session, org_id, payload.markup_scope, payload.target)
        for start in range(0, len(ids), BATCH):
            batch = set(ids[start : start + BATCH])
            async with self.transactions.begin(TenancyScope(org_id=org_id)) as session:
                await lock_catalogue(session, org_id)
                await recompute_listings(session, org_id, batch, datetime.now(UTC), self.outbox)


async def _product_ids(
    session: AsyncSession, org_id: UUID, scope: str, target: str | None
) -> list[UUID]:
    rows = _scope_statement(org_id, scope, target)
    if rows is None:
        return []
    return list(await session.scalars(rows))


def _scope_statement(org_id: UUID, scope: str, target: str | None) -> Select[UUID] | None:
    if scope == "all":
        return select(CatalogProduct.id).where(CatalogProduct.org_id == org_id)
    if scope == "category" and target:
        return select(CatalogProduct.id).where(
            CatalogProduct.org_id == org_id, CatalogProduct.category == target
        )
    if scope == "product" and target:
        # Событие называет товар идентификатором; ключ — в задачах, поставленных до него.
        product = _uuid(target)
        named = CatalogProduct.key == target if product is None else CatalogProduct.id == product
        return select(CatalogProduct.id).where(CatalogProduct.org_id == org_id, named)
    if scope == "vendor" and target:
        vendor = _uuid(target)
        return (
            None
            if vendor is None
            else select(ProductOffer.product_id)
            .where(ProductOffer.org_id == org_id, ProductOffer.vendor_id == vendor)
            .distinct()
        )
    return None


def _uuid(value: str) -> UUID | None:
    try:
        return UUID(value)
    except ValueError:
        return None
