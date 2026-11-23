"""A store's draft routes (`/v1/drafts`, G2.2)."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.orders.application.drafts import (
    AddLine,
    DraftFacts,
    DraftItemFacts,
    DraftPatch,
    Drafts,
)
from gorbusha.features.orders.application.send import DraftSender
from gorbusha.features.orders.channels.http.access import (
    AccountDependency,
    OrderAccess,
    require_store,
)
from gorbusha.features.orders.channels.http.order_out import OrderList, order_out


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


class DraftItemsIn(BaseModel):
    """A batch of market products to add."""

    model_config = ConfigDict(extra="forbid")

    items: Annotated[list[DraftItemIn], Field(min_length=1, max_length=200)]


class QuantityIn(BaseModel):
    """A new quantity for one line."""

    model_config = ConfigDict(extra="forbid")

    quantity: Annotated[int, Field(ge=1, le=9999)]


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


def build_drafts_router(
    drafts: Drafts,
    sender: DraftSender,
    transactions: HomeTransactions,
    ports: PortDirectory,
) -> APIRouter:
    """The store's open draft and its lines."""
    router = APIRouter(prefix="/v1/drafts", tags=["orders"])
    dependency = require_store(transactions, ports)
    _draft_routes(router, drafts, dependency)
    _item_routes(router, drafts, dependency)

    @router.post("/{draft_id}/send")
    async def send_draft(
        draft_id: UUID, access: Annotated[OrderAccess, Depends(dependency)]
    ) -> OrderList:
        """Split the draft into one order per supplier; a repeat returns the same orders."""
        found = await sender.send(access.home, access.account_id, access.user_id, draft_id)
        return OrderList(items=[order_out(item) for item in found])

    return router


def _draft_routes(router: APIRouter, drafts: Drafts, dependency: AccountDependency) -> None:
    @router.get("")
    async def list_drafts(
        access: Annotated[OrderAccess, Depends(dependency)],
    ) -> DraftList:
        """The store's open draft, if one exists."""
        found = await drafts.list(access.home, access.account_id)
        return DraftList(items=[draft_out(item) for item in found])

    @router.post("")
    async def create_draft(
        access: Annotated[OrderAccess, Depends(dependency)],
    ) -> DraftOut:
        """Return the open draft, creating it once."""
        return draft_out(await drafts.create(access.home, access.account_id, access.user_id))

    @router.get("/{draft_id}")
    async def read_draft(
        draft_id: UUID, access: Annotated[OrderAccess, Depends(dependency)]
    ) -> DraftOut:
        """One draft of this store."""
        return draft_out(await drafts.get(access.home, access.account_id, draft_id))

    @router.patch("/{draft_id}")
    async def change_draft(
        draft_id: UUID,
        body: DraftIn,
        access: Annotated[OrderAccess, Depends(dependency)],
    ) -> DraftOut:
        """Change delivery, payment or the comment."""
        return draft_out(
            await drafts.patch(
                access.home,
                access.account_id,
                draft_id,
                DraftPatch(body.delivery, body.payment, body.comment),
            )
        )

    @router.delete("/{draft_id}", status_code=204)
    async def delete_draft(
        draft_id: UUID, access: Annotated[OrderAccess, Depends(dependency)]
    ) -> Response:
        """Delete the open draft."""
        await drafts.delete(access.home, access.account_id, draft_id)
        return Response(status_code=204)


def _item_routes(router: APIRouter, drafts: Drafts, dependency: AccountDependency) -> None:
    @router.post("/{draft_id}/items")
    async def add_items(
        draft_id: UUID,
        body: DraftItemsIn,
        access: Annotated[OrderAccess, Depends(dependency)],
    ) -> DraftOut:
        """Add market products; the same supplier and product merges."""
        return draft_out(
            await drafts.add_items(
                access.home,
                access.account_id,
                draft_id,
                [AddLine(item.supplier_id, item.product_id, item.quantity) for item in body.items],
            )
        )

    @router.patch("/{draft_id}/items/{item_id}")
    async def change_quantity(
        draft_id: UUID,
        item_id: UUID,
        body: QuantityIn,
        access: Annotated[OrderAccess, Depends(dependency)],
    ) -> DraftOut:
        """Change one line's quantity."""
        return draft_out(
            await drafts.set_quantity(
                access.home, access.account_id, draft_id, item_id, body.quantity
            )
        )

    @router.delete("/{draft_id}/items/{item_id}")
    async def remove_item(
        draft_id: UUID,
        item_id: UUID,
        access: Annotated[OrderAccess, Depends(dependency)],
    ) -> DraftOut:
        """Remove one line."""
        return draft_out(
            await drafts.remove_item(access.home, access.account_id, draft_id, item_id)
        )
