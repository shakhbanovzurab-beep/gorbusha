"""The catalogue as an external key reads and writes it (G5.2, G5.3)."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.features.catalog.application.open_market import OpenMarketRows
from gorbusha.features.catalog.application.open_products import OpenProducts
from gorbusha.features.catalog.application.open_skus import OpenSkus
from gorbusha.features.catalog.contracts.open import (
    OpenCatalog,
    OpenCountryOffer,
    OpenPrice,
    OpenProductFilter,
    OpenProductPage,
    OpenSku,
    OpenStock,
    OpenSupplier,
)


class OpenCatalogService(OpenCatalog):
    """One entrance to the products, the market's flat rows and the supplier's SKUs."""

    def __init__(self, transactions: Transactions, outbox: EventOutbox) -> None:
        self._products = OpenProducts(transactions)
        self._market = OpenMarketRows(transactions)
        self._skus = OpenSkus(transactions, outbox)

    async def products(
        self, org_id: UUID, kind: str, filters: OpenProductFilter
    ) -> OpenProductPage:
        """Products with the best offer, keyset paged."""
        return await self._products.page(org_id, kind, filters)

    async def categories(self, org_id: UUID) -> tuple[str, ...]:
        """The categories the supplier's published listings belong to."""
        return await self._products.categories(org_id)

    async def offer(
        self,
        supplier_id: UUID,
        product_id: UUID,
        country: str,
        *,
        price_list_id: UUID | None = None,
    ) -> OpenCountryOffer | None:
        """The supplier's chosen or best offer of one product from one country."""
        return await self._products.offer(supplier_id, product_id, country, price_list_id)

    async def stock(self, org_id: UUID, kind: str, skus: tuple[str, ...]) -> tuple[OpenStock, ...]:
        """The stock of the requested SKUs."""
        return await self._market.stock(org_id, kind, skus)

    async def prices(
        self, org_id: UUID, kind: str, *, limit: int = 50, cursor: str | None = None
    ) -> tuple[tuple[OpenPrice, ...], str | None]:
        """The supplier's own purchase prices; a store never reads them (inv-8)."""
        return await self._market.prices(org_id, kind, limit=limit, cursor=cursor)

    async def suppliers(
        self, *, limit: int = 50, cursor: str | None = None
    ) -> tuple[tuple[OpenSupplier, ...], str | None]:
        """The active supplier directory, keyset paged."""
        return await self._market.suppliers(limit=limit, cursor=cursor)

    async def skus(self, supplier_id: UUID, skus: tuple[str, ...]) -> dict[str, OpenSku]:
        """The supplier's listings by SKU, for an open order's lines."""
        return await self._skus.skus(supplier_id, skus)

    async def sku_of(self, session: AsyncSession, org_id: UUID, product_id: UUID) -> str | None:
        """The SKU of a product in the database, for an event payload."""
        return await self._skus.sku_of(session, org_id, product_id)

    async def set_price(self, org_id: UUID, sku: str, price: Decimal) -> OpenPrice:
        """Update the SKU's purchase prices, rebuild its listing and announce the change."""
        return await self._skus.set_price(org_id, sku, price)

    async def set_stock(self, org_id: UUID, sku: str, stock: int) -> OpenStock:
        """Update the SKU's stock, rebuild its listing and announce the change."""
        return await self._skus.set_stock(org_id, sku, stock)
