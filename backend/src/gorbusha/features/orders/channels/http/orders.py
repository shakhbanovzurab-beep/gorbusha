"""The shared order routes (`/v1/orders`, G2.4)."""

import asyncio
from collections.abc import AsyncIterable
from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.pdf.invoice_pdf import build_invoice_pdf
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.web.pdf import pdf_response
from gorbusha.features.orders.application.context import ActorContext
from gorbusha.features.orders.application.invoice import order_invoice_document
from gorbusha.features.orders.application.orders import OrdersView
from gorbusha.features.orders.application.realtime import OrderTopics
from gorbusha.features.orders.channels.http.access import (
    AccountDependency,
    OrderAccess,
    require_orders,
)
from gorbusha.features.orders.channels.http.invoice_link import add_invoice_link_route
from gorbusha.features.orders.channels.http.order_out import OrderList, OrderOut, order_out
from gorbusha.features.orders.domain.orders import OrderStatus


class TransitionIn(BaseModel):
    """The next canonical status."""

    model_config = ConfigDict(extra="forbid")

    status: OrderStatus


class OrderIdsIn(BaseModel):
    """The selected orders of a bulk action."""

    model_config = ConfigDict(extra="forbid")

    ids: list[UUID] = Field(min_length=1, max_length=500)


class OrderBulkTransitionIn(BaseModel):
    """The selected orders and the status they move to when allowed."""

    model_config = ConfigDict(extra="forbid")

    ids: list[UUID] = Field(min_length=1, max_length=500)
    status: OrderStatus


class OrderBulkDeletedOut(BaseModel):
    """How many selected orders were deleted."""

    deleted: int


class OrderBulkTransitionOut(BaseModel):
    """How many selected orders moved and how many the rules left alone."""

    updated: int
    skipped: int


def build_orders_router(
    orders: OrdersView,
    transactions: Transactions,
    ports: PortDirectory,
    topics: OrderTopics,
) -> APIRouter:
    """Both sides read their own projection of the same order."""
    router = APIRouter(prefix="/v1/orders", tags=["orders"])
    dependency = require_orders(transactions, ports)
    _add_events_route(router, dependency, topics)
    _add_order_invoice_route(router, orders, dependency)
    add_invoice_link_route(router, orders, dependency, ports)

    @router.get("")
    async def list_orders(
        access: Annotated[OrderAccess, Depends(dependency)],
        status: Annotated[OrderStatus | None, Query()] = None,
        q: Annotated[str | None, Query(max_length=200)] = None,
    ) -> OrderList:
        """The account's orders, newest first, optionally by status or a text fragment."""
        found = await orders.list_orders(
            _actor(access), status=None if status is None else status.value, text=q
        )
        return OrderList(items=[order_out(item) for item in found])

    @router.post("/bulk/delete")
    async def bulk_delete(
        body: OrderIdsIn, access: Annotated[OrderAccess, Depends(dependency)]
    ) -> OrderBulkDeletedOut:
        """Delete several of this account's orders and release their held stock."""
        deleted = await orders.bulk_delete(_actor(access), tuple(body.ids))
        return OrderBulkDeletedOut(deleted=deleted)

    @router.post("/bulk/transition")
    async def bulk_transition(
        body: OrderBulkTransitionIn,
        access: Annotated[OrderAccess, Depends(dependency)],
    ) -> OrderBulkTransitionOut:
        """Move every allowed selected order and skip the ones this side may not move."""
        result = await orders.bulk_transition(_actor(access), tuple(body.ids), body.status.value)
        return OrderBulkTransitionOut(updated=result.updated, skipped=result.skipped)

    @router.get("/{order_id}")
    async def read_order(
        order_id: UUID, access: Annotated[OrderAccess, Depends(dependency)]
    ) -> OrderOut:
        """One order on this account's side."""
        return order_out(await orders.get(_actor(access), order_id))

    @router.post("/{order_id}/transition")
    async def transition(
        order_id: UUID,
        body: TransitionIn,
        access: Annotated[OrderAccess, Depends(dependency)],
    ) -> OrderOut:
        """Move the order when this side may."""
        return order_out(await orders.transition(_actor(access), order_id, body.status.value))

    @router.delete("/{order_id}", status_code=HTTPStatus.NO_CONTENT)
    async def delete_order(
        order_id: UUID, access: Annotated[OrderAccess, Depends(dependency)]
    ) -> None:
        """Delete one of this account's orders and release its held stock."""
        await orders.delete(_actor(access), order_id)

    @router.post("/{order_id}/cancel")
    async def cancel(
        order_id: UUID, access: Annotated[OrderAccess, Depends(dependency)]
    ) -> OrderOut:
        """Cancel before shipping and release the reservation."""
        return order_out(
            await orders.transition(_actor(access), order_id, OrderStatus.CANCELLED.value)
        )

    return router


def _add_order_invoice_route(
    router: APIRouter, orders: OrdersView, dependency: AccountDependency
) -> None:
    @router.get("/{order_id}/invoice")
    async def order_invoice(
        order_id: UUID, access: Annotated[OrderAccess, Depends(dependency)]
    ) -> Response:
        """Render the order invoice as an inline PDF for a new browser tab."""
        facts = await orders.get(_actor(access), order_id)
        data = await asyncio.to_thread(build_invoice_pdf, order_invoice_document(facts))
        return pdf_response(data, f"Накладная {facts.number}.pdf")


def _add_events_route(
    router: APIRouter, dependency: AccountDependency, topics: OrderTopics
) -> None:
    @router.get("/events", response_class=EventSourceResponse)
    async def events(
        access: Annotated[OrderAccess, Depends(dependency)],
    ) -> AsyncIterable[ServerSentEvent]:
        """The account's order status changes as they happen, with a comment every 20 s."""
        async for frame in topics.stream(access.account_id):
            if frame is None:
                yield ServerSentEvent(comment="ping")
            else:
                yield ServerSentEvent(data=frame, event=str(frame.get("type", "order")))


def _actor(access: OrderAccess) -> ActorContext:
    return ActorContext(access.account_id, access.user_id, access.kind)
