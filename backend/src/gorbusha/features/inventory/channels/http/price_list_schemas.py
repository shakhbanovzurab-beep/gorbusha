"""Request and response bodies of the store's stored price lists."""

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from gorbusha.features.inventory.application.price_list_store import (
    PriceListFacts,
    PriceListProductFacts,
)


class StorePriceListUploadIn(BaseModel):
    """The uploaded object to store as a price list or use as its replacement."""

    model_config = ConfigDict(extra="forbid")

    upload_id: UUID


class StorePriceListOut(BaseModel):
    """One uploaded store price list and how far its import has got."""

    id: UUID
    file_name: str
    file_size: int
    status: Literal["processing", "ready", "failed"]
    items_count: int
    error_code: str | None = None
    uploaded_at: datetime
    processed_at: datetime | None = None


class StorePriceListList(BaseModel):
    """The store's price lists, newest first."""

    items: list[StorePriceListOut]


class StorePriceListProductOut(BaseModel):
    """One manual product linked to a store price list."""

    id: UUID
    sku: str
    name: str
    category: str
    purchase_price: Decimal | None
    retail_price: Decimal | None
    stock: int


class StorePriceListDetailOut(BaseModel):
    """One price list with the products it currently links."""

    price_list: StorePriceListOut
    products: list[StorePriceListProductOut]


def price_list_out(facts: PriceListFacts) -> StorePriceListOut:
    """The contract's view of a stored price list."""
    return StorePriceListOut(
        id=facts.id,
        file_name=facts.file_name,
        file_size=facts.file_size,
        status=facts.status,
        items_count=facts.items_count,
        error_code=facts.error_code,
        uploaded_at=facts.uploaded_at,
        processed_at=facts.processed_at,
    )


def price_list_product_out(facts: PriceListProductFacts) -> StorePriceListProductOut:
    """The contract's view of a product linked to a price list."""
    return StorePriceListProductOut(
        id=facts.id,
        sku=facts.sku,
        name=facts.name,
        category=facts.category,
        purchase_price=facts.purchase_price,
        retail_price=facts.retail_price,
        stock=facts.stock,
    )
