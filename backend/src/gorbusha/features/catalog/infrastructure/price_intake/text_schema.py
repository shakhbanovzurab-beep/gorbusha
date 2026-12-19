"""One offer as the model returns it for one line, validated item by item."""

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from gorbusha.features.catalog.domain.price_intake.enums import Availability, PriceType


class ExtractedPrice(BaseModel):
    """One unit price a line states, with its meaning and currency."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    amount: Decimal = Field(gt=0, lt=1_000_000_000)
    price_type: PriceType = PriceType.BASE
    currency: str = Field(default="RUB", pattern=r"^[A-Z]{3}$")

    @field_validator("currency", mode="before")
    @classmethod
    def _currency(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = value.strip().upper()
            return cleaned if len(cleaned) == 3 and cleaned.isalpha() else "RUB"
        return "RUB" if value is None else value


class ExtractedOffer(BaseModel):
    """One offer extracted from one input line; a wrong field drops only this item."""

    model_config = ConfigDict(frozen=True, extra="ignore", str_strip_whitespace=True)

    row: int = Field(ge=1, le=1_000_000)
    name: str = Field(min_length=1, max_length=300)
    brand: str | None = Field(default=None, max_length=120)
    sku: str | None = Field(default=None, max_length=200)
    prices: list[ExtractedPrice] = Field(default_factory=list, max_length=8)
    region: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    stock_qty: int | None = Field(default=None, ge=0, le=10_000_000)
    availability: Availability = Availability.IN_STOCK
    delivery_date: date | None = None
    storage_gb: int | None = Field(default=None, ge=1, le=65_536)
    ram_gb: int | None = Field(default=None, ge=1, le=1024)
    color: str | None = Field(default=None, max_length=120)
    category: str | None = Field(default=None, max_length=120)
    supplier: str | None = Field(default=None, max_length=120)

    @field_validator("brand", "color", "sku", "category", "supplier", mode="before")
    @classmethod
    def _blank_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("prices", mode="before")
    @classmethod
    def _readable_prices(cls, value: object) -> object:
        # Неразборчивая цена выпадает одна: остальные цены строки остаются.
        if not isinstance(value, list):
            return []
        kept: list[object] = []
        for item in value:
            try:
                kept.append(ExtractedPrice.model_validate(item))
            except ValueError:
                continue
        return kept

    @field_validator("region", mode="before")
    @classmethod
    def _region(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = value.strip().upper()
            return cleaned if len(cleaned) == 2 and cleaned.isalpha() else None
        return value

    @field_validator("delivery_date", "storage_gb", "ram_gb", "stock_qty", mode="before")
    @classmethod
    def _unreadable_to_none(cls, value: object) -> object:
        # Неразборчивое необязательное поле не роняет предложение: оно просто пустое.
        return None if value == "" else value
