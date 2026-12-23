"""Reading and removing a store's stored price lists."""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from http import HTTPStatus
from typing import Literal, cast
from uuid import UUID

from sqlalchemy import delete, select

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.inventory.application.import_links import linked_products, shared_products
from gorbusha.features.inventory.infrastructure.records import (
    StorePriceList,
    StorePriceListProduct,
    StoreProduct,
)

type PriceListStatus = Literal["processing", "ready", "failed"]


@dataclass(frozen=True, slots=True)
class PriceListFacts:
    """A store price list as the import dialog lists it."""

    id: UUID
    file_name: str
    file_size: int
    status: PriceListStatus
    items_count: int
    error_code: str | None
    uploaded_at: datetime
    processed_at: datetime | None


@dataclass(frozen=True, slots=True)
class PriceListProductFacts:
    """One manual product linked to a store price list."""

    id: UUID
    sku: str
    name: str
    category: str
    purchase_price: Decimal | None
    retail_price: Decimal | None
    stock: int


@dataclass(frozen=True, slots=True)
class PriceListDetail:
    """A stored price list with the goods it currently links."""

    price_list: PriceListFacts
    products: tuple[PriceListProductFacts, ...]


def facts_of(record: StorePriceList) -> PriceListFacts:
    """The API facts of a stored price list."""
    return PriceListFacts(
        id=record.id,
        file_name=record.file_name,
        file_size=record.file_size,
        status=cast("PriceListStatus", record.status),
        items_count=record.items_count,
        error_code=record.error_code,
        uploaded_at=record.uploaded_at,
        processed_at=record.processed_at,
    )


async def load_price_lists(transactions: Transactions, org_id: UUID) -> tuple[PriceListFacts, ...]:
    """The store's price lists, newest first."""
    async with transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
        rows = await session.scalars(
            select(StorePriceList)
            .where(StorePriceList.org_id == org_id)
            .order_by(StorePriceList.uploaded_at.desc(), StorePriceList.id.desc())
        )
        return tuple(facts_of(row) for row in rows)


async def load_price_list_detail(
    transactions: Transactions, org_id: UUID, price_list_id: UUID
) -> PriceListDetail:
    """One price list and the manual goods linked to it."""
    async with transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
        record = await session.get(StorePriceList, price_list_id)
        if record is None or record.org_id != org_id:
            raise AppError("store_price_list_not_found", HTTPStatus.NOT_FOUND)
        rows = await session.scalars(
            select(StoreProduct)
            .join(StorePriceListProduct, StorePriceListProduct.product_id == StoreProduct.id)
            .where(
                StorePriceListProduct.org_id == org_id,
                StorePriceListProduct.price_list_id == price_list_id,
                StoreProduct.org_id == org_id,
                StoreProduct.manual.is_(True),
            )
            .order_by(StoreProduct.name, StoreProduct.sku)
        )
        products = tuple(
            PriceListProductFacts(
                id=row.id,
                sku=row.sku or "",
                name=row.name or "",
                category=row.category,
                purchase_price=row.purchase_price,
                retail_price=row.retail_price,
                stock=row.stock_adjustment,
            )
            for row in rows
        )
        return PriceListDetail(facts_of(record), products)


async def is_imported(transactions: Transactions, org_id: UUID, price_list_id: UUID) -> bool:
    """Whether the list's current file is already in the assortment."""
    async with transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
        status = await session.scalar(
            select(StorePriceList.status).where(
                StorePriceList.org_id == org_id, StorePriceList.id == price_list_id
            )
        )
    return status == "ready"


async def mark_price_list_failed(
    transactions: Transactions,
    org_id: UUID,
    price_list_id: UUID,
    file_key: str,
    error_code: str,
) -> None:
    """Mark the current file failed; a stale run never marks a replaced file, or one
    that another run has imported, failed."""
    now = datetime.now(UTC)
    async with transactions.begin(TenancyScope(org_id=org_id)) as session:
        record = await session.get(StorePriceList, price_list_id, with_for_update=True)
        if record is None or record.org_id != org_id or record.file_key != file_key:
            return
        if record.status == "ready":
            return
        record.status = "failed"
        record.error_code = error_code
        record.items_count = 0
        record.processed_at = now


async def remove_price_list(transactions: Transactions, org_id: UUID, price_list_id: UUID) -> None:
    """Remove a price list and the manual goods no other price list links."""
    async with transactions.begin(TenancyScope(org_id=org_id)) as session:
        record = await session.get(StorePriceList, price_list_id, with_for_update=True)
        if record is None or record.org_id != org_id:
            raise AppError("store_price_list_not_found", HTTPStatus.NOT_FOUND)
        linked = await linked_products(session, org_id, price_list_id)
        shared = await shared_products(session, org_id, price_list_id, linked)
        await session.delete(record)
        await session.flush()
        orphans = linked - shared
        if orphans:
            await session.execute(
                delete(StoreProduct).where(
                    StoreProduct.org_id == org_id,
                    StoreProduct.manual.is_(True),
                    StoreProduct.id.in_(orphans),
                )
            )
