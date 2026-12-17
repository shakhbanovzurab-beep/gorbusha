"""The catalogue's side of an order: quotes, reservations and stock (G2.2)."""

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.contracts.market import MarketQuote
from gorbusha.features.catalog.infrastructure.records import MarketListing
from gorbusha.features.workspaces.contracts import ACCOUNT_READER


class MarketStockService:
    """Reads sale listings and keeps their reserved stock in the supplier's scope."""

    def __init__(self, transactions: Transactions, ports: PortDirectory) -> None:
        self._transactions = transactions
        self._ports = ports

    async def quotes(
        self, supplier_org_id: UUID, product_ids: Sequence[UUID]
    ) -> Mapping[UUID, MarketQuote]:
        """The listings of these products, with the stock a store may still order."""
        if not product_ids:
            return {}
        reader = self._ports.get(ACCOUNT_READER)
        async with self._transactions.begin(
            TenancyScope(org_id=supplier_org_id), read_only=True
        ) as session:
            rows = list(
                await session.scalars(
                    select(MarketListing).where(
                        MarketListing.org_id == supplier_org_id,
                        MarketListing.product_id.in_(set(product_ids)),
                    )
                )
            )
            account = await reader.account(session, supplier_org_id)
        supplier_name = "" if account is None else account.name
        supplier_city = "" if account is None else account.city
        supplier_contact = "" if account is None else account.contact_name
        supplier_phone = "" if account is None else account.phone
        return {
            row.product_id: MarketQuote(
                product_id=row.product_id,
                supplier_org_id=row.org_id,
                supplier_name=supplier_name,
                supplier_city=supplier_city,
                supplier_contact=supplier_contact,
                supplier_phone=supplier_phone,
                name=row.name,
                sku=row.sku,
                price=row.sale_price,
                purchase_price=row.purchase_price,
                available=None if row.stock is None else max(0, row.stock - row.reserved_stock),
                currency=row.currency,
            )
            for row in rows
        }

    async def reserve(self, supplier_org_id: UUID, lines: Mapping[UUID, int]) -> None:
        """Hold the lines; one listing short of stock rolls the whole supplier back."""
        async with self._transactions.begin(TenancyScope(org_id=supplier_org_id)) as session:
            rows = await self._locked(session, supplier_org_id, lines)
            for product_id, quantity in lines.items():
                row = rows.get(product_id)
                if row is None:
                    raise AppError(
                        "listing_not_found",
                        HTTPStatus.CONFLICT,
                        params={"product_id": str(product_id)},
                    )
                if row.stock is not None and row.stock - row.reserved_stock < quantity:
                    raise AppError(
                        "stock_unavailable",
                        HTTPStatus.CONFLICT,
                        params={"product_id": str(product_id)},
                    )
                row.reserved_stock += quantity

    async def release(
        self,
        supplier_org_id: UUID,
        lines: Mapping[UUID, int],
        *,
        session: AsyncSession | None = None,
    ) -> None:
        """Give held stock back; an already released line adds nothing."""
        if session is not None:
            async with self._transactions.use_scope(session, TenancyScope(org_id=supplier_org_id)):
                await self._release_in(session, supplier_org_id, lines)
            return
        async with self._transactions.begin(TenancyScope(org_id=supplier_org_id)) as own:
            await self._release_in(own, supplier_org_id, lines)

    async def consume(
        self,
        supplier_org_id: UUID,
        lines: Mapping[UUID, int],
        *,
        session: AsyncSession | None = None,
    ) -> None:
        """Deliver the held stock: decrement stock and the reservation together."""
        if session is not None:
            async with self._transactions.use_scope(session, TenancyScope(org_id=supplier_org_id)):
                await self._consume_in(session, supplier_org_id, lines)
            return
        async with self._transactions.begin(TenancyScope(org_id=supplier_org_id)) as own:
            await self._consume_in(own, supplier_org_id, lines)

    async def _release_in(
        self, session: AsyncSession, supplier_org_id: UUID, lines: Mapping[UUID, int]
    ) -> None:
        for row in (await self._locked(session, supplier_org_id, lines)).values():
            row.reserved_stock = max(0, row.reserved_stock - lines[row.product_id])

    async def _consume_in(
        self, session: AsyncSession, supplier_org_id: UUID, lines: Mapping[UUID, int]
    ) -> None:
        now = datetime.now(UTC)
        for row in (await self._locked(session, supplier_org_id, lines)).values():
            quantity = lines[row.product_id]
            row.reserved_stock = max(0, row.reserved_stock - quantity)
            if row.stock is not None:
                row.stock = max(0, row.stock - quantity)
            # Отпечаток снимка видит доставку: витрина не держит старый остаток.
            row.updated_at = now

    @staticmethod
    async def _locked(
        session: AsyncSession, supplier_org_id: UUID, lines: Mapping[UUID, int]
    ) -> dict[UUID, MarketListing]:
        rows = await session.scalars(
            select(MarketListing)
            .where(
                MarketListing.org_id == supplier_org_id,
                MarketListing.product_id.in_(set(lines)),
            )
            .order_by(MarketListing.product_id)
            .with_for_update()
        )
        return {row.product_id: row for row in rows}
