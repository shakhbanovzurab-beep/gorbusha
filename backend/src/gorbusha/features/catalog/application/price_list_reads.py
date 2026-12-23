"""A supplier's price lists and their parse runs, as its screens show them (G1.2)."""

from dataclasses import dataclass
from datetime import datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.infrastructure.records import PriceList, PriceListImport, Vendor


@dataclass(frozen=True, slots=True)
class ImportFacts:
    """One parse run of a price list."""

    status: str
    stats: dict[str, object]
    errors: list[dict[str, object]]
    started_at: datetime
    finished_at: datetime | None


@dataclass(frozen=True, slots=True)
class PriceListFacts:
    """A price list as the supplier's screen lists it."""

    id: UUID
    vendor_id: UUID
    vendor_name: str
    kind: str
    file_name: str
    file_size: int
    comment: str
    status: str
    items_count: int
    error_code: str | None
    uploaded_at: datetime
    processed_at: datetime | None


@dataclass(frozen=True, slots=True)
class PriceListDetail:
    """The list and its recent parse runs."""

    price_list: PriceListFacts
    imports: tuple[ImportFacts, ...]


class PriceListReads:
    """Lists the account's price lists and their runs."""

    def __init__(self, transactions: Transactions) -> None:
        self._transactions = transactions

    async def list(
        self,
        org_id: UUID,
        *,
        kind: str | None = None,
        vendor_id: UUID | None = None,
        status: str | None = None,
    ) -> tuple[PriceListFacts, ...]:
        """The account's price lists, newest first, with optional filters."""
        query = (
            select(PriceList, Vendor.name)
            .join(Vendor, Vendor.id == PriceList.vendor_id)
            .where(PriceList.org_id == org_id)
            .order_by(PriceList.uploaded_at.desc())
        )
        if kind is not None:
            query = query.where(PriceList.kind == kind)
        if vendor_id is not None:
            query = query.where(PriceList.vendor_id == vendor_id)
        if status is not None:
            query = query.where(PriceList.status == status)
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            rows = await session.execute(query)
            return tuple(price_list_facts(record, name) for record, name in rows)

    async def detail(self, org_id: UUID, price_list_id: UUID) -> PriceListDetail:
        """The list and its five latest parse runs."""
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            row = (
                await session.execute(
                    select(PriceList, Vendor.name)
                    .join(Vendor, Vendor.id == PriceList.vendor_id)
                    .where(PriceList.id == price_list_id, PriceList.org_id == org_id)
                )
            ).one_or_none()
            if row is None:
                raise AppError("price_list_not_found", HTTPStatus.NOT_FOUND)
            imports = await session.scalars(
                select(PriceListImport)
                .where(
                    PriceListImport.org_id == org_id,
                    PriceListImport.price_list_id == price_list_id,
                )
                .order_by(PriceListImport.started_at.desc())
                .limit(5)
            )
            return PriceListDetail(
                price_list_facts(row[0], row[1]),
                tuple(
                    ImportFacts(
                        item.status,
                        dict(item.stats),
                        list(item.errors),
                        item.started_at,
                        item.finished_at,
                    )
                    for item in imports
                ),
            )


def price_list_facts(record: PriceList, name: str) -> PriceListFacts:
    """The stored list with its vendor's name."""
    return PriceListFacts(
        id=record.id,
        vendor_id=record.vendor_id,
        vendor_name=name,
        kind=record.kind,
        file_name=record.file_name,
        file_size=record.file_size,
        comment=record.comment,
        status=record.status,
        items_count=record.items_count,
        error_code=record.error_code,
        uploaded_at=record.uploaded_at,
        processed_at=record.processed_at,
    )
