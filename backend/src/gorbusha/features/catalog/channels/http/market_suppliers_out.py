"""The supplier directory's answer shapes."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel

from gorbusha.features.catalog.application.market_suppliers import MarketSupplierFacts


class MarketSupplierOut(BaseModel):
    """One supplier of the store's directory."""

    id: UUID
    name: str
    city: str
    status: str
    rating: Decimal | None
    contact_name: str
    phone: str
    telegram_username: str
    min_order: int | None
    products: int
    offers: int
    min_price: Decimal | None
    max_price: Decimal | None
    categories: list[str]
    updated_at: datetime | None
    avatar_url: str | None


class MarketSupplierList(BaseModel):
    """The real supplier directory."""

    items: list[MarketSupplierOut]


def directory_supplier_out(facts: MarketSupplierFacts) -> MarketSupplierOut:
    """One directory supplier as the route answers it."""
    return MarketSupplierOut(
        id=facts.id,
        name=facts.name,
        city=facts.city,
        status=facts.status,
        rating=facts.rating,
        contact_name=facts.contact_name,
        phone=facts.phone,
        telegram_username=facts.telegram_username,
        min_order=facts.min_order,
        products=facts.products,
        offers=facts.offers,
        min_price=facts.min_price,
        max_price=facts.max_price,
        categories=list(facts.categories),
        updated_at=facts.updated_at,
        avatar_url=facts.avatar_url,
    )
