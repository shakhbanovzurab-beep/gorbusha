"""What the open API answers with (`/v1/open`, G5.2)."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel

from gorbusha.features.orders.contracts.open import OpenOrder
from gorbusha.features.sales.contracts.open import OpenSale


class SupplierRefOut(BaseModel):
    id: UUID
    name: str


class ProductOut(BaseModel):
    id: UUID
    sku: str | None
    name: str
    brand: str
    price: Decimal
    currency: str
    stock: int | None
    supplier: SupplierRefOut
    updated_at: datetime


class ProductPageOut(BaseModel):
    items: list[ProductOut]
    next_cursor: str | None


class StockOut(BaseModel):
    sku: str | None
    stock: int | None
    updated_at: datetime


class StockPageOut(BaseModel):
    items: list[StockOut]


class PriceOut(BaseModel):
    sku: str | None
    price: Decimal
    supplier_id: UUID
    updated_at: datetime


class PricePageOut(BaseModel):
    items: list[PriceOut]
    next_cursor: str | None


class PartnerOut(BaseModel):
    id: UUID
    name: str
    city: str
    rating: Decimal | None = None
    min_order: int | None = None


class PartnerPageOut(BaseModel):
    items: list[PartnerOut]
    next_cursor: str | None


class StoreOut(BaseModel):
    id: UUID
    name: str
    city: str
    orders_30d: int
    total_30d: Decimal


class StorePageOut(BaseModel):
    items: list[StoreOut]
    next_cursor: str | None


class OpenOrderOut(BaseModel):
    id: UUID
    number: str
    store_id: UUID
    supplier_id: UUID
    status: str
    total: Decimal
    currency: str
    created_at: datetime
    updated_at: datetime


class OpenOrderPageOut(BaseModel):
    items: list[OpenOrderOut]
    next_cursor: str | None


class OpenSaleOut(BaseModel):
    id: UUID
    number: str
    store_id: UUID
    channel: str
    status: str
    total: Decimal
    occurred_at: datetime


class OpenSalePageOut(BaseModel):
    items: list[OpenSaleOut]
    next_cursor: str | None


def order_out(facts: OpenOrder) -> OpenOrderOut:
    """One order as the open API shows it."""
    return OpenOrderOut(
        id=facts.id,
        number=facts.number,
        store_id=facts.store_id,
        supplier_id=facts.supplier_id,
        status=facts.status,
        total=facts.total,
        currency=facts.currency,
        created_at=facts.created_at,
        updated_at=facts.updated_at,
    )


def sale_out(facts: OpenSale) -> OpenSaleOut:
    """One sale as the open API shows it."""
    return OpenSaleOut(
        id=facts.id,
        number=facts.number,
        store_id=facts.store_id,
        channel=facts.channel,
        status=facts.status,
        total=facts.total,
        occurred_at=facts.occurred_at,
    )
