"""Canonical rows and the quarantine that keeps a broken row away from them."""

from datetime import date
from decimal import Decimal
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from gorbusha.features.catalog.domain.price_intake.enums import (
    Availability,
    PriceType,
    SheetKind,
)

CURRENCY_CODE = r"^[A-Z]{3}$"
REGION_CODE = r"^[A-Z]{2}$"


class CanonicalRow(BaseModel):
    """One normalized offer, ready for a PostgreSQL row of the price catalogue."""

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    brand: str | None = None
    model: str = Field(min_length=1, max_length=300)
    ram_gb: int | None = Field(default=None, ge=1, le=1024)
    storage_gb: int | None = Field(default=None, ge=1, le=8192)
    color: str | None = Field(default=None, max_length=120)
    sku: str | None = Field(default=None, max_length=200)
    # Пусто только у строки списка остатков: она обновляет количество, а не цену.
    price: Decimal | None = Field(default=None, gt=0)
    currency: str = Field(default="RUB", pattern=CURRENCY_CODE)
    price_type: PriceType
    region: str | None = Field(default=None, pattern=REGION_CODE)
    stock_qty: int | None = Field(default=None, ge=0)
    availability: Availability = Availability.IN_STOCK
    delivery_date: date | None = None
    category: str | None = Field(default=None, max_length=120)
    supplier: str | None = Field(default=None, max_length=120)
    raw_name: str = Field(min_length=1, max_length=2000)
    raw_payload: dict[str, Any] = Field(default_factory=dict)

    @field_validator("brand", "color", "sku", "category", "supplier", mode="before")
    @classmethod
    def _blank_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("currency", mode="before")
    @classmethod
    def _upper_currency(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value

    @field_validator("region", mode="before")
    @classmethod
    def _upper_region(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip().upper()
            return stripped or None
        return value

    @model_validator(mode="after")
    def _preorder_has_no_stock(self) -> Self:
        # Предзаказ не обещает склад: остаток у него всегда пуст.
        if self.availability is Availability.PREORDER and self.stock_qty not in (None, 0):
            raise ValueError("preorder rows cannot carry a positive stock")
        if self.price is None and self.stock_qty is None:
            raise ValueError("a row needs a price or a stock quantity")
        return self


class QuarantineEntry(BaseModel):
    """One source row that did not become a canonical row, with its reason."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    sheet: str
    row: int = Field(ge=1)
    code: str = Field(min_length=1, max_length=80)
    detail: str | None = Field(default=None, max_length=1000)
    raw_payload: dict[str, Any] = Field(default_factory=dict)


class SheetResult(BaseModel):
    """What one sheet produced and what it rejected."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    sheet: str
    kind: SheetKind
    rows: tuple[CanonicalRow, ...] = ()
    quarantine: tuple[QuarantineEntry, ...] = ()
    fingerprint: str | None = None
    used_llm: bool = False
    cache_hit: bool = False
    fatal: str | None = None
