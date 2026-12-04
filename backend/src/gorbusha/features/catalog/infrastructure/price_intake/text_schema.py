"""The strict JSON shape a model returns for a batch of free-text lines."""

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from gorbusha.features.catalog.domain.price_intake.enums import Availability


class ExtractedOffer(BaseModel):
    """One offer extracted from one input line."""

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    row: int = Field(ge=1, le=1_000_000)
    name: str = Field(min_length=1, max_length=300)
    brand: str | None = Field(default=None, max_length=120)
    ram_gb: int | None = Field(default=None, ge=1, le=1024)
    storage_gb: int | None = Field(default=None, ge=1, le=8192)
    color: str | None = Field(default=None, max_length=120)
    sku: str | None = Field(default=None, max_length=200)
    price: Decimal = Field(gt=0)
    currency: str = Field(default="RUB", pattern=r"^[A-Z]{3}$")
    region: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    stock_qty: int | None = Field(default=None, ge=0)
    availability: Availability = Availability.IN_STOCK
    delivery_date: date | None = None

    @field_validator("brand", "color", "sku", mode="before")
    @classmethod
    def _blank_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("currency", mode="before")
    @classmethod
    def _currency(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = value.strip().upper()
            return cleaned if len(cleaned) == 3 and cleaned.isalpha() else "RUB"
        return value

    @field_validator("region", mode="before")
    @classmethod
    def _region(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = value.strip().upper()
            return cleaned if len(cleaned) == 2 and cleaned.isalpha() else None
        return value


class ExtractionBatch(BaseModel):
    """The model's answer for one batch of lines."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    items: list[ExtractedOffer]
