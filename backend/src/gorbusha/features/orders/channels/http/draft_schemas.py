"""The store's draft request and response shapes (G2.2)."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from gorbusha.features.orders.application.draft_facts import DraftFacts, DraftItemFacts


class DraftItemOut(BaseModel):
    """One line of a draft."""

    id: UUID
    supplier_id: UUID
    supplier_name: str
    product_id: UUID
    name: str
    sku: str | None
    quantity: int
    price: Decimal
    currency: str
    country: str | None


class DraftOut(BaseModel):
    """A draft and its lines."""

    id: UUID
    status: str
    delivery: str
    payment: str
    comment: str
    items: list[DraftItemOut]
    total: Decimal
    units: int
    supplier_count: int
    created_at: datetime
    updated_at: datetime


class DraftList(BaseModel):
    """The store's open drafts."""

    items: list[DraftOut]


class DraftIn(BaseModel):
    """The fields of a draft the store may change."""

    model_config = ConfigDict(extra="forbid")

    delivery: str | None = None
    payment: str | None = None
    comment: Annotated[str | None, Field(max_length=2000)] = None


class DraftItemIn(BaseModel):
    """One market product to add."""

    model_config = ConfigDict(extra="forbid")

    supplier_id: UUID
    product_id: UUID
    quantity: Annotated[int, Field(ge=1, le=9999)] = 1
    country: Annotated[
        str | None,
        Field(
            pattern="^([A-Z]{2})?$",
            description="ISO code of the country to order from; an empty string means the "
            "offers without a country, null means the listing's own offer.",
        ),
    ] = None


class DraftItemsIn(BaseModel):
    """A batch of market products to add."""

    model_config = ConfigDict(extra="forbid")

    items: Annotated[list[DraftItemIn], Field(min_length=1, max_length=200)]


class QuantityIn(BaseModel):
    """A new quantity for one line."""

    model_config = ConfigDict(extra="forbid")

    quantity: Annotated[int, Field(ge=1, le=9999)]


class DraftItemIdsIn(BaseModel):
    """The selected draft lines of a bulk action."""

    model_config = ConfigDict(extra="forbid")

    ids: Annotated[list[UUID], Field(min_length=1, max_length=5000)]


class DraftBulkQuantityIn(DraftItemIdsIn):
    """The selected draft lines and their new quantity."""

    quantity: Annotated[int, Field(ge=1, le=9999)]


class DraftBulkAdjustIn(DraftItemIdsIn):
    """The selected draft lines and the quantity delta."""

    delta: Annotated[int, Field(ge=-9998, le=9998)]


def item_out(facts: DraftItemFacts) -> DraftItemOut:
    return DraftItemOut(
        id=facts.id,
        supplier_id=facts.supplier_id,
        supplier_name=facts.supplier_name,
        product_id=facts.product_id,
        name=facts.name,
        sku=facts.sku,
        quantity=facts.quantity,
        price=facts.price,
        currency=facts.currency,
        country=facts.country,
    )


def draft_out(facts: DraftFacts) -> DraftOut:
    return DraftOut(
        id=facts.id,
        status=facts.status,
        delivery=facts.delivery,
        payment=facts.payment,
        comment=facts.comment,
        items=[item_out(item) for item in facts.items],
        total=facts.total,
        units=facts.units,
        supplier_count=facts.supplier_count,
        created_at=facts.created_at,
        updated_at=facts.updated_at,
    )
