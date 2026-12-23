"""Column plans and the deterministic header reading of table sheets.

A header cell is compared word by word, so a product name, a quantity and a wholesale price
header are understood: a field's phrase has to appear as whole words in the cell, the
longest phrase wins, and a price column carries its meaning (purchase, wholesale, retail,
pre-order or a bare `price`) and the currency its header prints.
"""

from typing import Final

from pydantic import BaseModel, ConfigDict, Field, field_validator

from gorbusha.features.catalog.domain.price_intake.amounts import currency_in
from gorbusha.features.catalog.domain.price_intake.brands import sheet_brand
from gorbusha.features.catalog.domain.price_intake.enums import PriceType
from gorbusha.features.catalog.domain.price_intake.sheets import (
    CellValue,
    RawSheet,
    compact,
    text_of,
)

HEADER_SCAN: Final = 30
KNOWN_FIELDS: Final = frozenset(
    {
        "name", "sku", "barcode", "brand", "stock", "region", "delivery_date", "category",
        "currency", "color", "storage", "supplier",
    }
)  # fmt: skip
# Фразы полей по убыванию силы: «модель» слабее «наименования», если в листе есть оба.
HEADER_ALIASES: Final = {
    "name": (
        "наименование", "название", "номенклатура", "товар", "продукт", "позиция", "модель",
        "name", "product", "item", "title", "model", "описание", "description",
    ),
    "sku": (
        "артикул", "код товара", "код вендора", "код производителя", "партномер", "part number",
        "part no", "pn", "sku", "mpn", "model code", "vendor code", "article", "код", "code",
    ),
    "barcode": ("штрихкод", "штрих код", "barcode", "ean", "upc", "gtin"),
    "brand": ("бренд", "производитель", "марка", "вендор", "brand", "manufacturer", "vendor"),
    "stock": (
        "остаток", "остатки", "количество", "кол во", "колво", "наличие", "склад", "в наличии",
        "stock", "qty", "quantity", "available", "availability", "шт",
    ),
    "region": ("страна", "регион", "происхождение", "country", "region", "origin"),
    "delivery_date": ("дата поставки", "срок поставки", "поставка", "delivery date", "eta"),
    "category": (
        "категория", "группа", "раздел", "тип товара", "вид товара", "группа товаров", "тип",
        "category", "group", "type",
    ),
    "currency": ("валюта", "currency"),
    "color": ("цвет", "color", "colour"),
    "storage": ("память", "объем памяти", "объем", "storage", "memory", "rom", "capacity"),
    "supplier": ("поставщик", "supplier"),
}  # fmt: skip
PRICE_WORDS: Final = (
    (PriceType.PURCHASE, ("закуп", "закупка", "закупочная", "входная", "себестоимость",
                          "purchase", "cost", "buy")),
    (PriceType.WHOLESALE, ("опт", "оптовая", "оптом", "дилер", "дилерская", "wholesale",
                           "dealer", "b2b", "мелкий опт", "крупный опт")),
    (PriceType.RETAIL, ("розница", "розничная", "розн", "ррц", "мрц", "rrp", "rrc", "msrp",
                        "retail", "продажа", "продажи", "реализации", "sale")),
    (PriceType.PREORDER, ("предзаказ", "preorder", "pre order")),
)  # fmt: skip
# Слова «это цена» — целыми словами: «Рубин» (склад) не «руб».
PRICE_MARKERS: Final = frozenset(
    {
        "цена", "цены", "цене", "ценой", "стоимость", "price", "prices", "прайс", "руб",
        "рублей", "rub", "rur", "usd", "eur", "cny", "долл",
    }
)  # fmt: skip
# Деньги, которые не цена товара: сумма строки, скидка, наценка.
NOT_PRICE: Final = ("сумма", "итого", "total", "amount", "скидк", "discount", "наценк", "markup")


class PriceColumn(BaseModel):
    """One column that carries an amount, what that amount means and its printed currency."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    column: int = Field(ge=0, le=500)
    price_type: PriceType
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")


class ColumnPlan(BaseModel):
    """How canonical fields map onto the columns of one table sheet."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    header_row: int = Field(ge=0, le=500)
    columns: dict[str, int] = Field(default_factory=dict)
    price_columns: tuple[PriceColumn, ...] = Field(default_factory=tuple)
    sheet_brand: str | None = Field(default=None, max_length=120)
    sheet_category: str | None = Field(default=None, max_length=120)
    default_currency: str = Field(default="RUB", pattern=r"^[A-Z]{3}$")

    @field_validator("columns")
    @classmethod
    def _known_columns(cls, value: dict[str, int]) -> dict[str, int]:
        unknown = set(value) - KNOWN_FIELDS
        if unknown:
            raise ValueError(f"unknown fields: {sorted(unknown)}")
        if any(index < 0 or index > 500 for index in value.values()):
            raise ValueError("column indexes must be between 0 and 500")
        return value

    @property
    def name_column(self) -> int | None:
        """The column that carries the product name."""
        return self.columns.get("name")

    def is_valid_for(self, width: int) -> bool:
        """Whether every referenced column exists in the sheet."""
        indexes = [*self.columns.values(), *(price.column for price in self.price_columns)]
        return bool(indexes) and all(index < width for index in indexes)


def heuristic_plan(sheet: RawSheet) -> ColumnPlan | None:
    """Find a header row and map its Russian or English column names onto the schema."""
    for number, row in sheet.filled_rows()[:HEADER_SCAN]:
        plan = plan_of_row(sheet, row, number - 1)
        if plan is not None and plan.is_valid_for(sheet.width):
            return plan
    return None


def plan_of_row(sheet: RawSheet, row: tuple[CellValue, ...], number: int) -> ColumnPlan | None:
    """The plan a row describes when it reads as a header: a name and at least one price."""
    columns: dict[str, tuple[int, int]] = {}
    prices: list[PriceColumn] = []
    for position, cell in enumerate(row):
        raw = text_of(cell)
        key = compact(raw)
        if not key or len(key) > 60:
            continue
        price = price_column(raw, position)
        if price is not None:
            prices.append(price)
            continue
        found = field_of(key)
        if found is not None:
            field, rank = found
            if field not in columns or rank < columns[field][1]:
                columns[field] = (position, rank)
    if "name" not in columns or not prices:
        return None
    currency = next((price.currency for price in prices if price.currency), None)
    return ColumnPlan(
        header_row=number,
        columns={field: position for field, (position, _) in columns.items()},
        price_columns=tuple(prices),
        sheet_brand=sheet_brand(sheet.name),
        default_currency=currency or "RUB",
    )


def field_of(key: str) -> tuple[str, int] | None:
    """The field a header names and the rank of its phrase (lower is stronger)."""
    words = f" {key} "
    best: tuple[str, int, int] | None = None
    for field, aliases in HEADER_ALIASES.items():
        for rank, alias in enumerate(aliases):
            if f" {alias} " in words and (best is None or len(alias) > best[2]):
                best = (field, rank, len(alias))
    return None if best is None else (best[0], best[1])


def price_column(raw: str, position: int) -> PriceColumn | None:
    """A price column with its meaning, or None when the header is not about price."""
    key = compact(raw)
    words = key.split()
    if "%" in raw or any(word.startswith(NOT_PRICE) for word in words):
        return None
    meaning = next(
        (kind for kind, stems in PRICE_WORDS if says_meaning(key, stems)),
        None,
    )
    priced = any(word in PRICE_MARKERS for word in words) or currency_in(raw) is not None
    if meaning is None and not priced:
        return None
    if meaning is None:
        meaning = PriceType.BASE
    elif not priced and field_of(key) is not None:
        return None
    return PriceColumn(column=position, price_type=meaning, currency=currency_in(raw))


def says_meaning(key: str, stems: tuple[str, ...]) -> bool:
    """Whether a compact text says a price meaning: a word starts with a stem or a phrase is in."""
    words = key.split()
    return any(
        f" {stem} " in f" {key} " if " " in stem else any(word.startswith(stem) for word in words)
        for stem in stems
    )
