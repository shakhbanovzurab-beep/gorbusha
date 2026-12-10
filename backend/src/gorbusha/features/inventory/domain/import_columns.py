"""Finding the header row of a price-list sheet and reading its cells by field."""

import re
from typing import Final

HEADER_SCAN: Final = 25

# Заголовки сравниваются без пробелов, знаков и регистра: «Цена, ₽» и «цена ₽» — одно и то же.
NAME = frozenset(
    {
        "наименование",
        "название",
        "товар",
        "продукт",
        "модель",
        "наиментовара",
        "наименованиетовара",
        "назваетовара",
        "наименованиепродукта",
        "name",
        "product",
        "productname",
        "itemname",
        "title",
    }
)
SKU = frozenset({"артикул", "артикулпоставщика", "sku", "код", "code", "vendorcode", "productcode"})
PURCHASE = frozenset(
    {
        "закупка",
        "закупочнаяцена",
        "ценазакупки",
        "purchaseprice",
        "purchase",
        "cost",
        "себестоимость",
    }
)
RETAIL = frozenset(
    {"ценапродажи", "розничнаяцена", "ценареализации", "retailprice", "retail", "saleprice"}
)
PRICE = frozenset({"цена", "ценазашт", "ценазаштуку", "price", "стоимость", "costprice"})
STOCK = frozenset(
    {
        "остаток",
        "остатки",
        "количество",
        "колво",
        "наличие",
        "колвонаскладе",
        "остатокнаскладе",
        "stock",
        "quantity",
        "qty",
        "available",
    }
)
SUPPLIER = frozenset({"поставщик", "supplier", "vendor", "поставщиктовара", "suppliername"})
CATEGORY = frozenset({"категория", "category", "группа", "раздел", "group", "categoryname"})
MEMORY = frozenset({"память", "объем", "объём", "storage", "memory", "rom"})
COLOR = frozenset({"цвет", "color", "colour"})
COUNTRY = frozenset({"страна", "происхождение", "country", "origin"})

FIELDS: Final = (
    ("name", NAME),
    ("sku", SKU),
    ("purchase", PURCHASE),
    ("retail", RETAIL),
    ("stock", STOCK),
    ("supplier", SUPPLIER),
    ("category", CATEGORY),
    ("memory", MEMORY),
    ("color", COLOR),
    ("country", COUNTRY),
    ("price", PRICE),
)


def find_header(rows: tuple[tuple[object, ...], ...]) -> tuple[int, dict[str, int]] | None:
    """The header row's index and its field columns, if the sheet has a usable header."""
    for index, row in enumerate(rows[:HEADER_SCAN]):
        columns: dict[str, int] = {}
        for position, value in enumerate(row):
            field = _field(_key(value))
            if field is not None and field not in columns:
                columns[field] = position
        has_price = any(name in columns for name in ("purchase", "retail", "price"))
        if "name" in columns and (has_price or "stock" in columns):
            return index, columns
    return None


def cell(cells: tuple[object, ...], columns: dict[str, int], field: str) -> object:
    """The raw value of a field in a row, or None when the column is missing."""
    index = columns.get(field)
    return None if index is None or index >= len(cells) else cells[index]


def cell_text(value: object) -> str:
    """A cell as trimmed text; a whole float reads as an integer."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def is_empty(cells: tuple[object, ...]) -> bool:
    """Whether every cell of the row is blank."""
    return all(not cell_text(value) for value in cells)


def _field(key: str) -> str | None:
    for field, aliases in FIELDS:
        if key in aliases:
            return field
    return None


def _key(value: object) -> str:
    text = cell_text(value).casefold().replace("ё", "е")
    text = re.sub(r"(руб[\w]*|rub[\w]*|₽)", "", text)
    return re.sub(r"[^0-9a-zа-я]+", "", text)
