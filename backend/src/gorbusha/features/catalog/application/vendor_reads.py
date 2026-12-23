"""The account's upstream vendors with the weight each carries in the catalogue."""

from dataclasses import dataclass
from datetime import datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import ScalarSelect, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.infrastructure.records import PriceList, ProductOffer, Vendor


@dataclass(frozen=True, slots=True)
class VendorFacts:
    """A vendor with the weight it carries in the catalogue."""

    id: UUID
    name: str
    price_lists: int
    products: int
    offers: int
    last_uploaded_at: datetime | None


class VendorReads:
    """Lists the account's vendors."""

    def __init__(self, transactions: Transactions) -> None:
        self._transactions = transactions

    async def list(self, org_id: UUID) -> tuple[VendorFacts, ...]:
        """The account's vendors, by name, with their price lists and offers."""
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            rows = await session.execute(
                select(
                    Vendor,
                    _price_lists_count(org_id),
                    _products_count(org_id),
                    _offers_count(org_id),
                    _last_upload(org_id),
                )
                .where(Vendor.org_id == org_id)
                .order_by(Vendor.name)
            )
            return tuple(
                VendorFacts(vendor.id, vendor.name, lists, products, offers, uploaded)
                for vendor, lists, products, offers, uploaded in rows
            )


async def vendor_facts(session: AsyncSession, org_id: UUID, vendor: Vendor) -> VendorFacts:
    """One vendor and its counts, in the caller's transaction."""
    lists, products, offers, uploaded = (
        await session.execute(
            select(
                _price_lists_count(org_id),
                _products_count(org_id),
                _offers_count(org_id),
                _last_upload(org_id),
            ).where(Vendor.id == vendor.id)
        )
    ).one()
    return VendorFacts(vendor.id, vendor.name, lists, products, offers, uploaded)


def _price_lists_count(org_id: UUID) -> ScalarSelect[int]:
    return (
        select(func.count(PriceList.id))
        .where(PriceList.vendor_id == Vendor.id, PriceList.org_id == org_id)
        .scalar_subquery()
    )


def _products_count(org_id: UUID) -> ScalarSelect[int]:
    return (
        select(func.count(func.distinct(ProductOffer.product_id)))
        .where(ProductOffer.vendor_id == Vendor.id, ProductOffer.org_id == org_id)
        .scalar_subquery()
    )


def _offers_count(org_id: UUID) -> ScalarSelect[int]:
    return (
        select(func.count(ProductOffer.id))
        .where(ProductOffer.vendor_id == Vendor.id, ProductOffer.org_id == org_id)
        .scalar_subquery()
    )


def _last_upload(org_id: UUID) -> ScalarSelect[datetime]:
    return (
        select(func.max(PriceList.uploaded_at))
        .where(PriceList.vendor_id == Vendor.id, PriceList.org_id == org_id)
        .scalar_subquery()
    )


async def vendor_name(session: AsyncSession, org_id: UUID, vendor_id: UUID) -> str:
    """The vendor's name, or 404 when it does not belong to the account."""
    name = await session.scalar(
        select(Vendor.name).where(Vendor.id == vendor_id, Vendor.org_id == org_id)
    )
    if name is None:
        raise AppError("vendor_not_found", HTTPStatus.NOT_FOUND)
    return name
