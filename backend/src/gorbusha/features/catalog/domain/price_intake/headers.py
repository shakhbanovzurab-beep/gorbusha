"""Column plans and deterministic header detection for table sheets."""

from typing import Final

from pydantic import BaseModel, ConfigDict, Field, field_validator

from gorbusha.features.catalog.domain.price_intake.enums import PriceType
from gorbusha.features.catalog.domain.price_intake.products import infer_brand
from gorbusha.features.catalog.domain.price_intake.sheets import (
    CellValue,
    RawSheet,
    clean_text,
    compact,
    text_of,
)

HEADER_SCAN: Final = 30
KNOWN_FIELDS: Final = frozenset(
    {"name", "sku", "brand", "stock", "region", "delivery_date", "category", "currency"}
)
HEADER_ALIASES: Final = {
    "name": ("наименование", "название", "товар", "продукт", "модель", "name", "product"),
    "sku": ("артикул", "код вендора", "код", "код товара", "sku", "model code", "part number"),
    "brand": ("вендор", "бренд", "производитель", "марка", "brand", "vendor", "manufacturer"),
    "stock": (
        "склад",
        "остаток",
        "остатки",
        "количество",
        "наличие",
        "кол во",
        "stock",
        "qty",
        "quantity",
    ),
    "region": ("страна", "регион", "country", "region", "происхождение"),
    "delivery_date": ("дата", "дата поставки", "срок поставки", "delivery date", "date"),
    "category": ("категория", "category", "группа", "тип"),
    "currency": ("валюта", "currency"),
}
FIELD_ALIASES: Final = {
    alias: field for field, aliases in HEADER_ALIASES.items() for alias in aliases
}
PRICE_HEADERS: Final = {
    "цена": PriceType.RETAIL,
    "цена руб": PriceType.RETAIL,
    "цена розница": PriceType.RETAIL,
    "розница": PriceType.RETAIL,
    "price": PriceType.RETAIL,
    "цена опт": PriceType.WHOLESALE,
    "цена оптом": PriceType.WHOLESALE,
    "опт": PriceType.WHOLESALE,
    "оптовая цена": PriceType.WHOLESALE,
    "wholesale": PriceType.WHOLESALE,
    "цена закуп": PriceType.PURCHASE,
    "закупка": PriceType.PURCHASE,
    "закупочная цена": PriceType.PURCHASE,
    "purchase price": PriceType.PURCHASE,
}


class PriceColumn(BaseModel):
    """One column that carries an amount and what that amount means."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    column: int = Field(ge=0, le=500)
    price_type: PriceType


class ColumnPlan(BaseModel):
    """How canonical fields map onto the columns of one table sheet."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    header_row: int = Field(ge=0, le=500)
    columns: dict[str, int] = Field(default_factory=dict)
    price_columns: tuple[PriceColumn, ...] = Field(min_length=1)
    sheet_brand: str | None = Field(default=None, max_length=120)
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
    """Find a header row and map Russian or English column names onto the schema."""
    for number, row in sheet.filled_rows()[:HEADER_SCAN]:
        plan = _plan_of_row(sheet, row, number - 1)
        if plan is not None and plan.is_valid_for(sheet.width):
            return plan
    return None


def _plan_of_row(sheet: RawSheet, row: tuple[CellValue, ...], number: int) -> ColumnPlan | None:
    columns: dict[str, int] = {}
    prices: list[PriceColumn] = []
    for position, cell in enumerate(row):
        key = compact(text_of(cell))
        if not key:
            continue
        field = FIELD_ALIASES.get(key)
        if field is not None and field not in columns:
            columns[field] = position
        price_type = _price_type(key)
        if price_type is not None:
            prices.append(PriceColumn(column=position, price_type=price_type))
    if "name" not in columns or not prices or len(columns) + len(prices) < 2:
        return None
    sheet_name = clean_text(sheet.name)
    sheet_brand = infer_brand("", sheet_name)
    return ColumnPlan(
        header_row=number,
        columns=columns,
        price_columns=tuple(prices),
        sheet_brand=None if sheet_brand == sheet_name else sheet_brand,
    )


def _price_type(key: str) -> PriceType | None:
    if key in PRICE_HEADERS:
        return PRICE_HEADERS[key]
    if "опт" in key:
        return PriceType.WHOLESALE
    if "закуп" in key:
        return PriceType.PURCHASE
    if "цена" in key or "price" in key or "розн" in key:
        return PriceType.RETAIL
    return None
