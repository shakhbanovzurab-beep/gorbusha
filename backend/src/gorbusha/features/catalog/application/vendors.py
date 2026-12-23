"""Vendors of a supplier's catalogue (G1.2)."""

from http import HTTPStatus
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.application.listing_rebuild import (
    drop_orphan_products,
    lock_catalogue,
    recompute_listings,
)
from gorbusha.features.catalog.application.vendor_reads import VendorFacts, vendor_facts
from gorbusha.features.catalog.domain.products import normalized_name
from gorbusha.features.catalog.infrastructure.market_records import MarkupRule
from gorbusha.features.catalog.infrastructure.records import PriceList, ProductOffer, Vendor


class Vendors:
    """Creates, renames and deletes the account's upstream vendors."""

    def __init__(self, transactions: Transactions, outbox: EventOutbox) -> None:
        self._transactions = transactions
        self._outbox = outbox

    async def create(self, org_id: UUID, name: str) -> VendorFacts:
        """A vendor unique by normalized name inside the account."""
        clean = _clean_name(name)
        vendor = Vendor(
            id=new_id(), org_id=org_id, name=clean, normalized_name=normalized_name(clean)
        )
        try:
            async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
                session.add(vendor)
                await session.flush()
        except IntegrityError as error:
            raise AppError("vendor_exists", HTTPStatus.CONFLICT) from error
        return VendorFacts(vendor.id, vendor.name, 0, 0, 0, None)

    async def rename(self, org_id: UUID, vendor_id: UUID, name: str) -> VendorFacts:
        """Rename a vendor; the normalized name stays unique inside the account."""
        clean = _clean_name(name)
        try:
            async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
                vendor = await session.get(Vendor, vendor_id, with_for_update=True)
                if vendor is None or vendor.org_id != org_id:
                    raise AppError("vendor_not_found", HTTPStatus.NOT_FOUND)
                vendor.name = clean
                vendor.normalized_name = normalized_name(clean)
                await session.flush()
                facts = await vendor_facts(session, org_id, vendor)
        except IntegrityError as error:
            raise AppError("vendor_exists", HTTPStatus.CONFLICT) from error
        return facts

    async def delete(self, org_id: UUID, vendor_id: UUID) -> None:
        """Remove a vendor with its price lists, offers and listings; shared products stay."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            await lock_catalogue(session, org_id)
            vendor = await session.get(Vendor, vendor_id, with_for_update=True)
            if vendor is None or vendor.org_id != org_id:
                raise AppError("vendor_not_found", HTTPStatus.NOT_FOUND)
            product_ids = set(
                await session.scalars(
                    select(ProductOffer.product_id).where(
                        ProductOffer.org_id == org_id,
                        ProductOffer.vendor_id == vendor_id,
                    )
                )
            )
            await session.execute(
                delete(PriceList).where(
                    PriceList.org_id == org_id, PriceList.vendor_id == vendor_id
                )
            )
            await session.execute(
                delete(MarkupRule).where(
                    MarkupRule.org_id == org_id,
                    MarkupRule.scope == "vendor",
                    MarkupRule.target == str(vendor_id),
                )
            )
            await drop_orphan_products(session, org_id, product_ids)
            await recompute_listings(session, org_id, product_ids, self._outbox)
            await session.execute(
                delete(Vendor).where(Vendor.id == vendor_id, Vendor.org_id == org_id)
            )


def _clean_name(name: str) -> str:
    clean = " ".join(name.split())
    if not 1 <= len(clean) <= 120:
        raise AppError("vendor_name_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    return clean
