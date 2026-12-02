"""The shared order routes (`/v1/orders`, G2.4)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.orders.application.orders import ActorContext, OrdersView
from gorbusha.features.orders.channels.http.access import OrderAccess, require_orders
from gorbusha.features.orders.channels.http.order_out import OrderList, OrderOut, order_out
from gorbusha.features.orders.domain.orders import OrderStatus


class TransitionIn(BaseModel):
    """The next canonical status."""

    model_config = ConfigDict(extra="forbid")

    status: OrderStatus


def build_orders_router(
    orders: OrdersView, transactions: HomeTransactions, ports: PortDirectory
) -> APIRouter:
    """Both sides read their own projection of the same order."""
    router = APIRouter(prefix="/v1/orders", tags=["orders"])
    dependency = require_orders(transactions, ports)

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

    @router.post("/{order_id}/cancel")
    async def cancel(
        order_id: UUID, access: Annotated[OrderAccess, Depends(dependency)]
    ) -> OrderOut:
        """Cancel before shipping and release the reservation."""
        return order_out(
            await orders.transition(_actor(access), order_id, OrderStatus.CANCELLED.value)
        )

    return router


def _actor(access: OrderAccess) -> ActorContext:
    return ActorContext(access.home, access.account_id, access.user_id, access.kind)
