"""Vendors of a supplier's catalogue (G1.2)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import ScalarSelect, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.application.importer import (
    drop_orphan_products,
    recompute_listings,
)
from gorbusha.features.catalog.domain.products import normalized_name
from gorbusha.features.catalog.infrastructure.records import (
    MarketListing,
    MarkupRule,
    PriceList,
    ProductOffer,
    Vendor,
)


@dataclass(frozen=True, slots=True)
class VendorFacts:
    """A vendor with the weight it carries in the catalogue."""

    id: UUID
    name: str
    price_lists: int
    products: int
    offers: int
    last_uploaded_at: datetime | None


class Vendors:
    """Creates, lists, renames and deletes the account's upstream vendors."""

    def __init__(self, transactions: HomeTransactions) -> None:
        self._transactions = transactions

    async def create(self, home: Home, org_id: UUID, name: str) -> VendorFacts:
        """A vendor unique by normalized name inside the account."""
        clean = _clean_name(name)
        vendor = Vendor(
            id=new_id(), org_id=org_id, name=clean, normalized_name=normalized_name(clean)
        )
        try:
            async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
                session.add(vendor)
                await session.flush()
        except IntegrityError as error:
            raise AppError("vendor_exists", HTTPStatus.CONFLICT) from error
        return VendorFacts(vendor.id, vendor.name, 0, 0, 0, None)

    async def rename(self, home: Home, org_id: UUID, vendor_id: UUID, name: str) -> VendorFacts:
        """Rename a vendor; the normalized name stays unique inside the account."""
        clean = _clean_name(name)
        try:
            async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
                vendor = await session.get(Vendor, vendor_id, with_for_update=True)
                if vendor is None or vendor.org_id != org_id:
                    raise AppError("vendor_not_found", HTTPStatus.NOT_FOUND)
                vendor.name = clean
                vendor.normalized_name = normalized_name(clean)
                await session.flush()
                facts = await _facts(session, org_id, vendor)
        except IntegrityError as error:
            raise AppError("vendor_exists", HTTPStatus.CONFLICT) from error
        return facts

    async def delete(self, home: Home, org_id: UUID, vendor_id: UUID) -> None:
        """Remove a vendor with its price lists, offers and listings; shared products stay."""
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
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
            await session.execute(
                delete(MarketListing).where(
                    MarketListing.org_id == org_id,
                    MarketListing.product_id.in_(product_ids),
                )
            )
            await drop_orphan_products(session, org_id, product_ids)
            await recompute_listings(session, org_id, product_ids, now)
            await session.execute(
                delete(Vendor).where(Vendor.id == vendor_id, Vendor.org_id == org_id)
            )

    async def list(self, home: Home, org_id: UUID) -> tuple[VendorFacts, ...]:
        """The account's vendors, by name, with their price lists and offers."""
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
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


async def _facts(session: AsyncSession, org_id: UUID, vendor: Vendor) -> VendorFacts:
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


def _clean_name(name: str) -> str:
    clean = " ".join(name.split())
    if not 1 <= len(clean) <= 120:
        raise AppError("vendor_name_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    return clean


async def vendor_name(session: AsyncSession, org_id: UUID, vendor_id: UUID) -> str:
    """The vendor's name, or 404 when it does not belong to the account."""
    name = await session.scalar(
        select(Vendor.name).where(Vendor.id == vendor_id, Vendor.org_id == org_id)
    )
    if name is None:
        raise AppError("vendor_not_found", HTTPStatus.NOT_FOUND)
    return name
