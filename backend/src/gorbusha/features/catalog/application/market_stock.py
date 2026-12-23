"""The catalogue's side of an order: quotes, reservations and stock (G2.2)."""

from collections.abc import AsyncIterator, Mapping, Sequence
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.country_stock import (
    country_quotes,
    moved,
    take_from_offers,
)
from gorbusha.features.catalog.application.listing_rebuild import (
    among,
    lock_catalogue,
    withdraw_listings,
)
from gorbusha.features.catalog.contracts.market import CountryLines, CountryQuote, MarketQuote
from gorbusha.features.catalog.infrastructure.market_records import MarketListing
from gorbusha.features.catalog.infrastructure.records import ProductOffer
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountFacts


class MarketStockService:
    """Reads sale listings and keeps their reserved stock in the supplier's scope."""

    def __init__(self, transactions: Transactions, ports: PortDirectory) -> None:
        self._transactions = transactions
        self._ports = ports

    async def quotes(
        self,
        supplier_org_id: UUID,
        product_ids: Sequence[UUID],
        *,
        session: AsyncSession | None = None,
    ) -> Mapping[UUID, MarketQuote]:
        """The listings of these products, with the stock a store may still order."""
        if not product_ids:
            return {}
        reader = self._ports.get(ACCOUNT_READER)
        if session is None:
            async with self._transactions.begin(
                TenancyScope(org_id=supplier_org_id), read_only=True
            ) as own:
                rows = await _listings(own, supplier_org_id, product_ids)
                countries = await country_quotes(own, supplier_org_id, rows)
                account = await reader.account(own, supplier_org_id)
        else:
            async with self._writing(supplier_org_id, session) as own:
                rows = await _listings(own, supplier_org_id, product_ids, lock=True)
                countries = await country_quotes(own, supplier_org_id, rows)
                account = await reader.account(own, supplier_org_id)
        return {row.product_id: _quote(row, account, countries[row.product_id]) for row in rows}

    async def reserve(
        self,
        supplier_org_id: UUID,
        lines: Mapping[UUID, int],
        *,
        countries: CountryLines | None = None,
        session: AsyncSession | None = None,
    ) -> None:
        """Hold the lines; one listing short of stock rolls the whole supplier back."""
        named = countries or {}
        async with self._writing(supplier_org_id, session) as own:
            rows = {
                row.product_id: row
                for row in await _listings(own, supplier_org_id, lines, lock=True)
            }
            quotes = await country_quotes(
                own, supplier_org_id, [row for key, row in rows.items() if named.get(key)]
            )
            for product_id, quantity in lines.items():
                row = rows.get(product_id)
                if row is None:
                    raise _refused("listing_not_found", product_id)
                if row.stock is not None and row.stock - row.reserved_stock < quantity:
                    raise _refused("stock_unavailable", product_id)
                units = named.get(product_id, {})
                for country, wanted in units.items():
                    quote = quotes[product_id].get(country)
                    if quote is None:
                        raise _refused("listing_not_found", product_id)
                    if quote.available is not None and quote.available < wanted:
                        raise _refused("stock_unavailable", product_id)
                row.reserved_stock += quantity
                row.reserved_countries = moved(row.reserved_countries, units, 1)

    async def release(
        self,
        supplier_org_id: UUID,
        lines: Mapping[UUID, int],
        *,
        countries: CountryLines | None = None,
        session: AsyncSession | None = None,
    ) -> None:
        """Give held stock back; an already released line adds nothing."""
        async with self._writing(supplier_org_id, session) as own:
            rows = await _listings(own, supplier_org_id, lines, lock=True)
            for row in rows:
                row.reserved_stock = max(0, row.reserved_stock - lines[row.product_id])
                row.reserved_countries = moved(
                    row.reserved_countries, (countries or {}).get(row.product_id, {}), -1
                )
            await _withdraw_unoffered(own, supplier_org_id, rows)

    async def consume(
        self,
        supplier_org_id: UUID,
        lines: Mapping[UUID, int],
        *,
        countries: CountryLines | None = None,
        session: AsyncSession | None = None,
    ) -> None:
        """Deliver the held stock: the listing, its reservation and the offers go down together."""
        now = datetime.now(UTC)
        named = countries or {}
        async with self._writing(supplier_org_id, session) as own:
            # Раньше строк: пересборка читает предложения и пишет их сумму в остаток листинга.
            await lock_catalogue(own, supplier_org_id)
            rows = await _listings(own, supplier_org_id, lines, lock=True)
            gone = await take_from_offers(
                own, supplier_org_id, lines, named, {row.best_offer_id for row in rows}
            )
            for row in rows:
                row.reserved_stock = max(0, row.reserved_stock - lines[row.product_id])
                row.reserved_countries = moved(
                    row.reserved_countries, named.get(row.product_id, {}), -1
                )
                if row.stock is not None:
                    row.stock = max(0, row.stock - gone[row.product_id])
                # Отпечаток снимка видит доставку: витрина не держит старый остаток.
                row.updated_at = now
            await _withdraw_unoffered(own, supplier_org_id, rows)

    @asynccontextmanager
    async def _writing(
        self, supplier_org_id: UUID, session: AsyncSession | None
    ) -> AsyncIterator[AsyncSession]:
        """The supplier's scope: inside the caller's transaction, or in one of its own."""
        scope = TenancyScope(org_id=supplier_org_id)
        if session is None:
            async with self._transactions.begin(scope) as own:
                yield own
            return
        async with self._transactions.use_scope(session, scope):
            yield session


async def _listings(
    session: AsyncSession,
    supplier_org_id: UUID,
    product_ids: Sequence[UUID] | Mapping[UUID, int],
    *,
    lock: bool = False,
) -> list[MarketListing]:
    """The listings in the order of their products: every writer locks them in this order."""
    statement = (
        select(MarketListing)
        .where(
            MarketListing.org_id == supplier_org_id,
            among(MarketListing.product_id, set(product_ids)),
        )
        .order_by(MarketListing.product_id)
    )
    if lock:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    return list(await session.scalars(statement))


async def _withdraw_unoffered(
    session: AsyncSession, supplier_org_id: UUID, listings: Sequence[MarketListing]
) -> None:
    """Drop listings that only this order kept: no price list offers the product any more."""
    freed = {row.product_id for row in listings if row.reserved_stock == 0 and row.stock == 0}
    if not freed:
        return
    offered = await session.scalars(
        select(ProductOffer.product_id).where(
            ProductOffer.org_id == supplier_org_id, among(ProductOffer.product_id, freed)
        )
    )
    unoffered = sorted(freed.difference(offered))
    await withdraw_listings(session, supplier_org_id, unoffered, datetime.now(UTC))


def _refused(code: str, product_id: UUID) -> AppError:
    return AppError(code, HTTPStatus.CONFLICT, params={"product_id": str(product_id)})


def _quote(
    row: MarketListing, account: AccountFacts | None, countries: Mapping[str, CountryQuote]
) -> MarketQuote:
    return MarketQuote(
        product_id=row.product_id,
        supplier_org_id=row.org_id,
        supplier_name="" if account is None else account.name,
        supplier_city="" if account is None else account.city,
        supplier_contact="" if account is None else account.contact_name,
        supplier_phone="" if account is None else account.phone,
        name=row.name,
        sku=row.sku,
        price=row.sale_price,
        purchase_price=row.purchase_price,
        available=None if row.stock is None else max(0, row.stock - row.reserved_stock),
        currency=row.currency,
        countries=countries,
    )
