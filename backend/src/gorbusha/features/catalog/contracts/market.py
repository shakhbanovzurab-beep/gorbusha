"""What another slice may ask the catalogue about a listing (G2.2)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.keys import PortKey

# Сколько единиц товара заказано из каждой названной страны; пустой код — поставщик её не назвал.
type CountryLines = Mapping[UUID, Mapping[str, int]]


@dataclass(frozen=True, slots=True)
class CountryQuote:
    """What a listing's units from one country cost and how many are left."""

    price: Decimal
    purchase_price: Decimal
    sku: str | None
    available: int | None


@dataclass(frozen=True, slots=True)
class MarketQuote:
    """The sale price, stock and identity of one supplier's listing."""

    product_id: UUID
    supplier_org_id: UUID
    supplier_name: str
    supplier_city: str
    supplier_contact: str
    supplier_phone: str
    name: str
    sku: str | None
    price: Decimal
    purchase_price: Decimal
    available: int | None
    currency: str
    countries: Mapping[str, CountryQuote] = field(default_factory=dict)

    def from_country(self, country: str | None) -> MarketQuote | None:
        """The quote of the units from this country; None when the supplier has no such offer.

        Without a country it is the listing itself, at the price of its best offer.
        """
        if country is None:
            return self
        own = self.countries.get(country)
        if own is None:
            return None
        return replace(
            self,
            price=own.price,
            purchase_price=own.purchase_price,
            sku=own.sku,
            available=own.available,
        )


class MarketStock(Protocol):
    """Reads a supplier's listings and holds or releases their stock."""

    async def quotes(
        self,
        supplier_org_id: UUID,
        product_ids: Sequence[UUID],
        *,
        session: AsyncSession | None = None,
    ) -> Mapping[UUID, MarketQuote]:
        """The listings of these products at this supplier; missing ids are absent.

        With `session` the listings stay locked until the caller's transaction ends: the price
        and the stock it was quoted are the ones it reserves. A caller that quotes several
        suppliers goes through them in the order of their ids, or two orders deadlock.
        """
        ...

    async def reserve(
        self,
        supplier_org_id: UUID,
        lines: Mapping[UUID, int],
        *,
        countries: CountryLines | None = None,
        session: AsyncSession | None = None,
    ) -> None:
        """Hold stock for the sent order; a listing without enough stock refuses.

        `countries` says how many of a product's `lines` units were ordered from a named
        country: that country must have them, and they stay held there.

        With `session` the hold joins the caller's transaction, so stock is never held for an
        order that was not written.
        """
        ...

    async def release(
        self,
        supplier_org_id: UUID,
        lines: Mapping[UUID, int],
        *,
        countries: CountryLines | None = None,
        session: AsyncSession | None = None,
    ) -> None:
        """Release a held reservation; a repeat changes nothing.

        With `session` the change joins the caller's transaction under the supplier's scope,
        so an order's status and its stock move commit or roll back together.
        """
        ...

    async def consume(
        self,
        supplier_org_id: UUID,
        lines: Mapping[UUID, int],
        *,
        countries: CountryLines | None = None,
        session: AsyncSession | None = None,
    ) -> None:
        """Turn a held reservation into a stock decrement on delivery, optionally in `session`.

        The units leave the supplier's offers too: a listing's stock is their sum, and the next
        rebuild would otherwise put the delivered units back on sale. Units ordered from a
        country leave that country's offers only.
        """
        ...


MARKET_STOCK: PortKey[MarketStock] = PortKey("catalog.market_stock")
