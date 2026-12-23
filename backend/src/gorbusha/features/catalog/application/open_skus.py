"""A supplier's SKUs in the open catalogue: what they resolve to, their price and stock."""

from datetime import UTC, datetime
from decimal import Decimal
from http import HTTPStatus
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.application.listing_rebuild import lock_catalogue, recompute_listings
from gorbusha.features.catalog.contracts.events import StockChanged
from gorbusha.features.catalog.contracts.open import OpenPrice, OpenSku, OpenStock
from gorbusha.features.catalog.infrastructure.market_records import MarketListing
from gorbusha.features.catalog.infrastructure.records import ProductOffer


class OpenSkus:
    """Reads and changes the offers behind a supplier's SKUs."""

    def __init__(self, transactions: Transactions, outbox: EventOutbox) -> None:
        self._transactions = transactions
        self._outbox = outbox

    async def skus(self, supplier_id: UUID, skus: tuple[str, ...]) -> dict[str, OpenSku]:
        """The supplier's listings by SKU."""
        wanted = tuple(dict.fromkeys(sku.strip() for sku in skus if sku.strip()))
        if not wanted:
            return {}
        async with self._transactions.begin(
            TenancyScope(org_id=supplier_id), read_only=True
        ) as session:
            rows = (
                await session.execute(
                    select(
                        ProductOffer.sku,
                        ProductOffer.product_id,
                        MarketListing.name,
                        MarketListing.sale_price,
                        MarketListing.currency,
                    )
                    .join(
                        MarketListing,
                        sa.and_(
                            MarketListing.org_id == ProductOffer.org_id,
                            MarketListing.product_id == ProductOffer.product_id,
                        ),
                    )
                    .where(
                        ProductOffer.org_id == supplier_id,
                        ProductOffer.sku.in_(wanted),
                    )
                )
            ).all()
        found: dict[str, OpenSku] = {}
        for row in rows:
            if row.sku is not None and row.sku not in found:
                found[row.sku] = OpenSku(row.product_id, row.name, row.sale_price, row.currency)
        return found

    async def sku_of(self, session: AsyncSession, org_id: UUID, product_id: UUID) -> str | None:
        """The SKU of the product's listing."""
        return await session.scalar(
            select(MarketListing.sku).where(
                MarketListing.org_id == org_id, MarketListing.product_id == product_id
            )
        )

    async def set_price(self, org_id: UUID, sku: str, price: Decimal) -> OpenPrice:
        """Update the SKU's purchase prices and rebuild its listing."""
        if price <= 0:
            raise AppError("price_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            await lock_catalogue(session, org_id)
            offers = await _sku_offers(session, org_id, sku)
            if not offers:
                raise AppError("product_not_found", HTTPStatus.NOT_FOUND)
            products = {offer.product_id for offer in offers}
            for offer in offers:
                offer.price = price
            await session.flush()
            await recompute_listings(session, org_id, products, self._outbox, now)
            session.expire_all()
            listing = await session.scalar(
                select(MarketListing)
                .where(
                    MarketListing.org_id == org_id,
                    MarketListing.product_id.in_(products),
                )
                .order_by(MarketListing.updated_at.desc())
            )
            if listing is None:
                raise AppError("product_not_found", HTTPStatus.NOT_FOUND)
            return OpenPrice(sku, listing.purchase_price, org_id, listing.updated_at)

    async def set_stock(self, org_id: UUID, sku: str, stock: int) -> OpenStock:
        """Update the SKU's stock and rebuild its listing."""
        if stock < 0:
            raise AppError("stock_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            await lock_catalogue(session, org_id)
            offers = await _sku_offers(session, org_id, sku)
            if offers:
                products = {offer.product_id for offer in offers}
                # Остаток артикула — сумма его предложений: число получает лучшее, остальные пусты.
                for position, offer in enumerate(offers):
                    offer.stock = 0 if position else stock
                await session.flush()
                await recompute_listings(session, org_id, products, self._outbox, now)
            session.expire_all()
            listing = await session.scalar(
                select(MarketListing).where(
                    MarketListing.org_id == org_id, MarketListing.sku == sku
                )
            )
            if listing is None:
                raise AppError("product_not_found", HTTPStatus.NOT_FOUND)
            if not offers:
                listing.stock = stock
                listing.updated_at = now
            await self._outbox.add(
                session,
                StockChanged(org_id=org_id, product_id=listing.product_id, stock=listing.stock),
            )
            return OpenStock(sku, listing.stock, listing.updated_at)


async def _sku_offers(session: AsyncSession, org_id: UUID, sku: str) -> list[ProductOffer]:
    """The SKU's offers from every price list, the cheapest first."""
    return list(
        await session.scalars(
            select(ProductOffer)
            .where(ProductOffer.org_id == org_id, ProductOffer.sku == sku)
            .order_by(ProductOffer.price, ProductOffer.uploaded_at, ProductOffer.id)
        )
    )
