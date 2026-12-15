"""What a store's purchase may be planned from: every supplier's orderable listing (ADR 0098).

A listing is what an order line names: the supplier, its catalogue product and the price the
order is charged — the price of the offer the supplier chose for it, from one country. Two
listings are the same product only when their sameness key agrees (ADR 0097); the country
is the listing's own, and `countries` names every country the supplier has it from.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from gorbusha.core.ports.keys import PortKey


@dataclass(frozen=True, slots=True)
class MarketOffer:
    """One supplier's orderable listing, at the price an order line takes now."""

    supplier_id: UUID
    supplier_name: str
    # Наименьшая сумма заказа поставщика в валюте рынка; 0 — без ограничения.
    min_order: int
    # Товар каталога поставщика: его называет строка заказа.
    product_id: UUID
    name: str
    brand: str
    storage: str | None
    color: str | None
    sameness: str
    country: str | None
    countries: tuple[str, ...]
    price: Decimal
    # Сколько ещё можно заказать: остаток без резерва; None — поставщик остатка не ведёт.
    available: int | None
    currency: str


class MarketOffers(Protocol):
    """Finds the market's orderable listings by the words of a product."""

    async def find(self, query: str, limit: int) -> tuple[MarketOffer, ...]:
        """The listings whose brand, name or SKU hold every word of the query, cheapest first;
        a number and its unit are separate words, so «256GB» finds «256 GB» too."""
        ...


MARKET_OFFERS: PortKey[MarketOffers] = PortKey("catalog.market_offers")
