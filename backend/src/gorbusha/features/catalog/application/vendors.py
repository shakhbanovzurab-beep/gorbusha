"""Vendors of a supplier's catalogue (G1.2)."""

from dataclasses import dataclass
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.domain.products import normalized_name
from gorbusha.features.catalog.infrastructure.records import Vendor


@dataclass(frozen=True, slots=True)
class VendorFacts:
    """A vendor as the price-list form lists it."""

    id: UUID
    name: str


class Vendors:
    """Creates and lists the account's upstream vendors."""

    def __init__(self, transactions: HomeTransactions) -> None:
        self._transactions = transactions

    async def create(self, home: Home, org_id: UUID, name: str) -> VendorFacts:
        """A vendor unique by normalized name inside the account."""
        clean = " ".join(name.split())
        if not 1 <= len(clean) <= 120:
            raise AppError("vendor_name_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        vendor = Vendor(
            id=new_id(), org_id=org_id, name=clean, normalized_name=normalized_name(clean)
        )
        try:
            async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
                session.add(vendor)
                await session.flush()
        except IntegrityError as error:
            raise AppError("vendor_exists", HTTPStatus.CONFLICT) from error
        return VendorFacts(vendor.id, vendor.name)

    async def list(self, home: Home, org_id: UUID) -> tuple[VendorFacts, ...]:
        """The account's vendors, by name."""
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            rows = await session.scalars(
                select(Vendor).where(Vendor.org_id == org_id).order_by(Vendor.name)
            )
            return tuple(VendorFacts(row.id, row.name) for row in rows)


async def vendor_name(session: AsyncSession, org_id: UUID, vendor_id: UUID) -> str:
    """The vendor's name, or 404 when it does not belong to the account."""
    name = await session.scalar(
        select(Vendor.name).where(Vendor.id == vendor_id, Vendor.org_id == org_id)
    )
    if name is None:
        raise AppError("vendor_not_found", HTTPStatus.NOT_FOUND)
    return name
