"""A store's price-list rows and what is skipped (2026-12-12).

A row without a SKU gets a stable generated one from its name, so the next import of the
same list updates it instead of adding a twin.
"""

import hashlib
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

MAX_ROWS: Final = 5000
COUNTRIES: Final = {
    "AE": "ОАЭ", "AU": "Австралия", "CA": "Канада", "CN": "Китай", "DE": "Германия",
    "EG": "Египет", "ES": "Испания", "EU": "Европа", "FR": "Франция", "GB": "Великобритания",
    "HK": "Гонконг", "IL": "Израиль", "IN": "Индия", "IT": "Италия", "JP": "Япония",
    "KR": "Корея", "KZ": "Казахстан", "MY": "Малайзия", "PL": "Польша", "RU": "Россия",
    "SA": "Саудовская Аравия", "SG": "Сингапур", "TH": "Таиланд", "TR": "Турция",
    "US": "США", "VN": "Вьетнам", "ZA": "ЮАР",
}  # fmt: skip


@dataclass(frozen=True, slots=True)
class RowProblem:
    """A skipped row with the reason the store can act on."""

    sheet: str
    row: int
    code: str


@dataclass(frozen=True, slots=True)
class ImportRow:
    """One readable product row; a missing price or stock stays None."""

    sheet: str
    row: int
    name: str
    sku: str
    supplier: str
    category: str
    purchase_price: Decimal | None
    retail_price: Decimal | None
    stock: int | None
    generated_sku: bool = False
    memory: str = ""
    color: str = ""
    country: str = ""


def generated_sku(name: str) -> str:
    """A stable SKU for a row that has none: the same name, the same SKU."""
    return f"AUTO-{hashlib.sha256(name.casefold().encode()).hexdigest()[:12].upper()}"


def memory_label(gigabytes: int | None) -> str:
    """Storage as the store's card shows it: `128 ГБ`, `1 ТБ`."""
    if gigabytes is None:
        return ""
    if gigabytes >= 1024 and gigabytes % 1024 == 0:
        return f"{gigabytes // 1024} ТБ"
    return f"{gigabytes} ГБ"
