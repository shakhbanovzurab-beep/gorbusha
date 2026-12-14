"""What the supplier's Excel-like sheet changes in one offer line."""

from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CatalogOfferEditIn(BaseModel):
    """One offer's country, supplier, purchase price, stock and SKU; only the sent ones change.

    A null stock means the quantity is unknown; a null or empty SKU removes it.
    """

    model_config = ConfigDict(extra="forbid")

    country: str | None = Field(default=None, max_length=8)
    vendor_id: UUID | None = None
    price: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    stock: int | None = Field(default=None, ge=0)
    sku: str | None = Field(default=None, max_length=120)
