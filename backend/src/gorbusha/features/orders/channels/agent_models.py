"""Inputs and outputs of Leo's `orders` toolset models (G8.7, ADR 0098 LO-D5)."""

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

OrderStatusName = Literal["sent", "processing", "packed", "shipped", "delivered", "cancelled"]


class Strict(BaseModel):
    """Arguments the model sends: a field the schema lacks is refused."""

    model_config = {"extra": "forbid"}


class ListOrders(Strict):
    """Which orders to list."""

    status: OrderStatusName | None = Field(
        default=None, description="Only orders in this status; null lists every status."
    )
    limit: int = Field(default=10, ge=1, le=20, description="How many orders to return.")


class FoundOrder(BaseModel):
    """One order as the account sees it."""

    id: UUID = Field(description="The order's id.")
    number: str = Field(description="The order's number.")
    status: str = Field(description="The order's status.")
    total: Decimal = Field(description="The order's total, in its currency.")
    units: int = Field(description="How many units the order holds.")
    counterparty: str = Field(
        description=(
            "The name of the other side: supplier for a store's purchase, store for a "
            "supplier's sale."
        )
    )
    counterparty_role: Literal["store", "supplier"] = Field(
        description=(
            "The other side's role: supplier for a store's purchase, store for a supplier's sale."
        )
    )
    created_at: datetime = Field(description="When the order was made.")
    expected_at: datetime | None = Field(description="When delivery is expected; null is unknown.")


class FoundOrders(BaseModel):
    """The orders found, with more of them behind the limit."""

    orders: list[FoundOrder] = Field(description="The orders, newest first.")
    more: bool = Field(description="Whether the account has more orders in this status.")


class DraftLine(Strict):
    supplier_id: UUID = Field(description="The market supplier's id.")
    product_id: UUID = Field(description="The market product's id.")
    quantity: int = Field(ge=1, le=999, description="How many units.")


class ChangeDraft(Strict):
    draft_id: UUID | None = Field(
        default=None, description="The open draft's id; null makes or reuses one."
    )
    items: list[DraftLine] = Field(min_length=1, max_length=50, description="The lines to add.")


class SendDraft(Strict):
    draft_id: UUID = Field(description="The open draft's id.")


class ChangeOrder(Strict):
    order_id: UUID = Field(description="The order's id from orders.list.")
    status: OrderStatusName = Field(description="Its new status.")


class OrderWriteOut(BaseModel):
    """What a store-order write made or changed."""

    action: str = Field(description="draft, send or status.")
    draft_id: UUID | None = Field(description="The draft touched, when there is one.")
    order_ids: list[UUID] = Field(description="The orders a draft became.")
    order_id: UUID | None = Field(description="The order changed, when there is one.")
    status: str | None = Field(description="The order's status now.")
    items: int | None = Field(description="The draft's lines now.")
    total: Decimal | None = Field(description="The draft's total now.")
