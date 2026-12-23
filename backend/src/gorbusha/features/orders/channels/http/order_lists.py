"""The list of `/v1/orders` and the numbers beside it (G2.4)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from gorbusha.core.pagination.page import PageRequest, page_parameters
from gorbusha.features.orders.application.order_list import (
    ORDERS_MAX_PAGE,
    ORDERS_PAGE,
    OrderFilter,
    OrderLists,
)
from gorbusha.features.orders.channels.http.access import AccountDependency, OrderAccess
from gorbusha.features.orders.channels.http.order_out import (
    OrderCountsOut,
    OrderPageOut,
    OrderSummaryOut,
    counts_out,
    order_out,
    summary_out,
)
from gorbusha.features.orders.domain.orders import OrderStatus

OrderPageRequest = Annotated[PageRequest, Depends(page_parameters(ORDERS_PAGE, ORDERS_MAX_PAGE))]


def add_order_list_routes(
    router: APIRouter, lists: OrderLists, dependency: AccountDependency
) -> None:
    """The page, the counts for the menu and the summary for the orders screen."""

    @router.get("")
    async def list_orders(
        access: Annotated[OrderAccess, Depends(dependency)],
        request: OrderPageRequest,
        status: Annotated[list[OrderStatus] | None, Query(max_length=6)] = None,
        counterparty: UUID | None = None,
        q: Annotated[str | None, Query(max_length=200)] = None,
    ) -> OrderPageOut:
        """A page of the account's orders, newest first; any of the statuses, one other side."""
        page = await lists.page(
            access.actor, OrderFilter(tuple(status or ()), counterparty, q), request
        )
        return OrderPageOut(
            items=[order_out(item) for item in page.items], next_cursor=page.next_cursor
        )

    @router.get("/counts")
    async def count_orders(access: Annotated[OrderAccess, Depends(dependency)]) -> OrderCountsOut:
        """How many of the account's orders stand in each status."""
        return counts_out(await lists.counts(access.actor))

    @router.get("/summary")
    async def summarise_orders(
        access: Annotated[OrderAccess, Depends(dependency)],
    ) -> OrderSummaryOut:
        """The counts, the sum without cancelled orders and every counterparty."""
        return summary_out(await lists.summary(access.actor))
