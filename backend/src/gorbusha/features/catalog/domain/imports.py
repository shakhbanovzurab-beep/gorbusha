"""What a price-list import produces (G1.2): parsed rows, rejected rows, the file's kind.

The file is read by the intake (`application/price_intake`, `PRICE_LIST_READER`); these are
the shapes the catalogue's importer writes.
"""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Final

from gorbusha.features.catalog.domain.places import OfferPlace
from gorbusha.features.catalog.domain.supplier_groups import SupplierGroup

MAX_ERRORS: Final = 200


class PriceListKind(StrEnum):
    """What a file is: current prices, a pre-order list or stock quantities."""

    PRICE = "price"
    PREORDER = "preorder"
    STOCK = "stock"


class PriceListStatus(StrEnum):
    """How far an import has got."""

    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class ParsedRow:
    """One readable row of a price list."""

    row: int
    name: str
    brand: str
    sku: str | None
    price: Decimal | None
    stock: int | None
    currency: str
    storage: str | None
    place: OfferPlace | None
    # Цвет из колонки поставщика или из названия, как его прочитал импорт.
    color: str | None = None
    group: SupplierGroup | None = None


@dataclass(frozen=True, slots=True)
class RowError:
    """A row skipped by the parser, with the reason and the field."""

    row: int
    code: str
    field: str | None = None


@dataclass(frozen=True, slots=True)
class ParseResult:
    """The rows read and the rows skipped; `fatal` names a file that has no header."""

    rows: tuple[ParsedRow, ...]
    errors: tuple[RowError, ...]
    fatal: str | None = None
    skipped: int = 0
