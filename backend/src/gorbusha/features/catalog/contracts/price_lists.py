"""Reading an uploaded price list: the catalogue's intake as other slices use it.

A store imports its own assortment through the same reader as a supplier's catalogue: one
engine for every file the platform takes. An offer carries every price its row states, by
meaning, already in roubles; the caller chooses which one it needs.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Final, Protocol

from gorbusha.core.ports.keys import PortKey
from gorbusha.features.catalog.domain.supplier_groups import SupplierGroup

# Значения цены строки: закупка, опт, розница, предзаказ и «просто цена».
PURCHASE: Final = "purchase"
WHOLESALE: Final = "wholesale"
RETAIL: Final = "retail"
PREORDER: Final = "preorder"
BASE: Final = "base"


@dataclass(frozen=True, slots=True)
class ReadOffer:
    """One product row of the file with everything it states."""

    sheet: str
    row: int
    name: str
    brand: str | None
    sku: str | None
    category: str | None
    supplier: str | None
    # Цены по значению, в рублях; исходная валюта — в `source_currency`.
    prices: Mapping[str, Decimal]
    stock: int | None
    preorder: bool
    storage_gb: int | None = None
    ram_gb: int | None = None
    color: str | None = None
    region: str | None = None
    # Значок категории предложения у поставщика (🎧, ⌚): так его прайс делит товары.
    emoji: str | None = None
    source_currency: str = "RUB"
    # Группа товара в дереве самого поставщика.
    group: SupplierGroup | None = None


@dataclass(frozen=True, slots=True)
class ReadProblem:
    """A row that could not be read, with the reason."""

    sheet: str
    row: int
    code: str


@dataclass(frozen=True, slots=True)
class ReadPriceList:
    """What a file gave: its offers, its unread rows and a file-level refusal."""

    offers: tuple[ReadOffer, ...]
    problems: tuple[ReadProblem, ...] = ()
    skipped: int = 0
    fatal: str | None = None
    used_model: bool = False
    counters: Mapping[str, int] = field(default_factory=dict)


class PriceListReader(Protocol):
    """Reads any supported price-list file into offers."""

    async def read(self, filename: str, data: bytes) -> ReadPriceList:
        """The file's offers; an unreadable file is a result with `fatal` set, never raised."""
        ...


PRICE_LIST_READER: Final = PortKey[PriceListReader]("catalog.price_list_reader")
