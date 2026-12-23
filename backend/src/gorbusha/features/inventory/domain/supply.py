"""What a store decided about the suppliers' goods in its showcase, and whom it buys from.

A supplier's good is told by its key: the identical product has one key whoever sells it
(ADR 0125). The store chooses the scope of the broadcast, may leave a supplier out, and may
decide about one good: whether it is shown, who supplies it and what it costs.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from typing import Final, Protocol
from uuid import UUID

from gorbusha.features.inventory.domain.markup import StoreMarkup

# Как категории рынка называются в дереве магазина, пока он их не переименовал.
CATEGORY_NAMES: Final[Mapping[str, str]] = {
    "phones": "Смартфоны",
    "laptops": "Ноутбуки",
    "wearables": "Часы и браслеты",
    "tablets": "Планшеты",
    "glasses": "Очки",
    "audio": "Аудио",
    "desktops": "Десктопы",
    "accessories": "Аксессуары",
    "vr": "VR-гарнитуры",
    "smart_home": "Умный дом",
}


class SupplyScope(StrEnum):
    """Which of the suppliers' goods the showcase takes without a decision about each."""

    ALL = "all"
    SELECTED = "selected"


class Identity(Protocol):
    """Which product a listing is."""

    @property
    def model(self) -> str: ...
    @property
    def key(self) -> str: ...
    @property
    def country(self) -> str: ...


class Listing(Protocol):
    """One supplier's product from one country as the store can order it now."""

    @property
    def identity(self) -> Identity: ...
    @property
    def supplier_id(self) -> UUID: ...
    @property
    def supplier_name(self) -> str: ...
    @property
    def product_id(self) -> UUID: ...
    @property
    def place(self) -> str: ...
    @property
    def name(self) -> str: ...
    @property
    def category(self) -> str: ...
    @property
    def memory(self) -> str: ...
    @property
    def color(self) -> str: ...
    @property
    def price(self) -> Decimal: ...
    @property
    def available(self) -> int: ...


@dataclass(frozen=True, slots=True)
class SupplySettings:
    """The broadcast as the store set it up."""

    enabled: bool = False
    scope: SupplyScope = SupplyScope.ALL
    suppliers_off: frozenset[UUID] = frozenset()
    # Код категории рынка → категория магазина; пустая строка — без категории.
    categories: Mapping[str, str] = field(default_factory=dict)

    def category_of(self, code: str) -> str:
        """The store's category for a category of the market."""
        return self.categories.get(code, CATEGORY_NAMES.get(code, ""))


@dataclass(frozen=True, slots=True)
class Decision:
    """The store's decisions about one good; absent ones follow the general settings."""

    included: bool | None = None
    supplier_id: UUID | None = None
    markup: StoreMarkup | None = None
    retail_price: Decimal | None = None
    category: str | None = None
    settled: int = 0


NO_DECISION: Final = Decision()


@dataclass(frozen=True, slots=True)
class SupplyFacts:
    """The suppliers' side of a showcase position (ADR 0125)."""

    sku: str
    # Показаны ли в витрине единицы поставщика; без трансляции остаются только свои.
    broadcast: bool
    supplier_id: UUID | None
    supplier_name: str
    product_id: UUID | None
    price: Decimal | None
    available: int
    # Сколько единиц поставщика вошло в остаток позиции.
    offered: int
    # Свои единицы; меньше нуля — продано до закупки.
    balance: int
    incoming: int
    suppliers: int
    below_cost: bool
    cost: Decimal | None
    markup: StoreMarkup | None
    fixed_price: Decimal | None
    # Все артикулы, строки и купленные товары, которые сошлись в позиции.
    skus: tuple[str, ...]
    rows: tuple[UUID, ...] = ()
    products: tuple[UUID, ...] = ()


def is_broadcast(settings: SupplySettings, decision: Decision) -> bool:
    """Whether the store shows the suppliers' units of this good."""
    if decision.included is not None:
        return decision.included
    return settings.scope is SupplyScope.ALL


def ranked[L: Listing](
    listings: Sequence[L], settings: SupplySettings, decision: Decision
) -> tuple[L, ...]:
    """The suppliers to buy the good from, the first choice first.

    The preferred supplier leads while it has the good; then whoever has it, cheapest first.
    A sold-out supplier only names the good until somebody has it again.
    """
    allowed = [item for item in listings if item.supplier_id not in settings.suppliers_off]
    return tuple(
        sorted(
            allowed,
            key=lambda item: (
                item.available <= 0,
                item.supplier_id != decision.supplier_id,
                item.price,
                item.supplier_name.casefold(),
                str(item.product_id),
                item.place,
            ),
        )
    )
