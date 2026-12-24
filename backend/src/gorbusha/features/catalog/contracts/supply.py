"""Every supplier's goods a store may sell before buying them (ADR 0125).

A listing here is what an order line names: one supplier's catalogue product from one country,
at that country's price. A product a supplier brings from three countries is three listings.
Two listings with one `key` are the identical product — brand, model, memory, RAM, colour
(ADR 0097) and country — whoever sells it. The key is derived from those characteristics
alone, so it survives a change of supplier.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Protocol
from uuid import UUID, uuid5

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.keys import PortKey
from gorbusha.features.catalog.contracts.traits import GoodTraits


def good_id(product_id: UUID, country: str | None) -> UUID:
    """The id a store knows a bought product by: every named country is a good of its own.

    An order that names no country keeps the product's id, as all orders before the country
    was recorded; the same product and country always give the same id.
    """
    return product_id if country is None else uuid5(product_id, country)


@dataclass(frozen=True, slots=True)
class GoodIdentity:
    """Which product a good is: `model` ignores the country, `key` does not."""

    model: str
    key: str
    # Код ISO; пусто — страна не названа, и с товаром известной страны он не совпадает.
    country: str


@dataclass(frozen=True, slots=True)
class SupplyListing:
    """One supplier's product from one country as a store can order it now."""

    identity: GoodIdentity
    supplier_id: UUID
    supplier_name: str
    # Товар каталога поставщика: его называет строка заказа.
    product_id: UUID
    # Страна предложения, как её называет строка заказа; пусто — поставщик её не назвал.
    place: str
    sku: str
    name: str
    category: str
    memory: str
    color: str
    price: Decimal
    # Сколько ещё можно заказать из этой страны; неизвестный остаток — ноль.
    available: int
    # Страна, чью цену показывает карточка поставщика: её берёт заказ без страны.
    best: bool
    # Группа товара у самого поставщика, от верхней: подсказка о типе, а не категория магазина.
    groups: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class SupplyGoods:
    """The market's goods at one moment, indexed by the ways a store looks them up."""

    # Предложения одного товара, дешёвые первыми.
    by_key: Mapping[str, tuple[SupplyListing, ...]]
    # По `good_id` каждой страны; по самому товару — страна, которую берёт заказ без страны.
    by_product: Mapping[UUID, SupplyListing]
    # Коды стран, из которых поставщики везут модель.
    countries: Mapping[str, tuple[str, ...]]
    # Что говорит о товаре его название — одно на ключ, кто бы его ни поставлял (ADR 0128).
    traits: Mapping[str, GoodTraits] = field(default_factory=dict)
    # Все слова названий рынка: слово категории, которого нет у товара, но есть здесь, —
    # это другой товар, а не непонятое слово.
    vocabulary: frozenset[str] = frozenset()
    # Отпечаток набора моделей: меняется, когда на рынке появляется или исчезает модель.
    models: str = ""


class MarketSupply(Protocol):
    """Reads the suppliers' goods and tells which product a store's own good is."""

    async def goods(self, session: AsyncSession) -> SupplyGoods:
        """Every active supplier's listing in roubles, in the caller's transaction."""
        ...

    async def listings_of(
        self, session: AsyncSession, products: Collection[UUID]
    ) -> Mapping[UUID, SupplyListing]:
        """The listings of these products alone, by `good_id` as in `SupplyGoods.by_product`."""
        ...

    def identify(
        self, name: str, *, memory: str = "", color: str = "", country: str = ""
    ) -> GoodIdentity | None:
        """The product a name and its characteristics describe; None when the name says no
        brand and model to compare by."""
        ...


MARKET_SUPPLY: PortKey[MarketSupply] = PortKey("catalog.market_supply")
