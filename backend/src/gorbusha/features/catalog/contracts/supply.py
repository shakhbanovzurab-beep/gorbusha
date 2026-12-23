"""Every supplier's goods a store may sell before buying them (ADR 0125).

A listing here is what an order line names: one supplier's catalogue product at the price and
from the country the order takes. Two listings with one `key` are the identical product —
brand, model, memory, RAM, colour (ADR 0097) and country — whoever sells it. The key is
derived from those characteristics alone, so it survives a change of supplier.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.keys import PortKey


@dataclass(frozen=True, slots=True)
class GoodIdentity:
    """Which product a good is: `model` ignores the country, `key` does not."""

    model: str
    key: str
    # Код ISO; пусто — страна не названа, и с товаром известной страны он не совпадает.
    country: str


@dataclass(frozen=True, slots=True)
class SupplyListing:
    """One supplier's product as a store can order it now."""

    identity: GoodIdentity
    supplier_id: UUID
    supplier_name: str
    # Товар каталога поставщика: его называет строка заказа.
    product_id: UUID
    sku: str
    name: str
    category: str
    memory: str
    color: str
    price: Decimal
    # Сколько ещё можно заказать из страны этой цены; неизвестный остаток — ноль.
    available: int


@dataclass(frozen=True, slots=True)
class SupplyGoods:
    """The market's goods at one moment, indexed by the ways a store looks them up."""

    # Предложения одного товара, дешёвые первыми.
    by_key: Mapping[str, tuple[SupplyListing, ...]]
    by_product: Mapping[UUID, SupplyListing]
    # Коды стран, из которых поставщики везут модель.
    countries: Mapping[str, tuple[str, ...]]


class MarketSupply(Protocol):
    """Reads the suppliers' goods and tells which product a store's own good is."""

    async def goods(self, session: AsyncSession) -> SupplyGoods:
        """Every active supplier's listing in roubles, in the caller's transaction."""
        ...

    def identify(
        self, name: str, *, memory: str = "", color: str = "", country: str = ""
    ) -> GoodIdentity | None:
        """The product a name and its characteristics describe; None when the name says no
        brand and model to compare by."""
        ...


MARKET_SUPPLY: PortKey[MarketSupply] = PortKey("catalog.market_supply")
