"""What sent orders hold at their suppliers, and how that stock leaves the hold.

A change of several orders moves the stock of each supplier once, with the quantities of one
product added up, and goes through the suppliers in the order of their ids. Moving it order
by order locked the listings in the order of the orders, and two bulk changes that shared
two products locked them the opposite way round.
"""

from collections.abc import Collection, Iterable, Mapping
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.catalog.contracts.market import MarketStock
from gorbusha.features.orders.domain.orders import OrderStatus, ReservationState
from gorbusha.features.orders.infrastructure.records import OrderReservation

SETTLED: Mapping[OrderStatus, ReservationState] = {
    OrderStatus.DELIVERED: ReservationState.CONSUMED,
    OrderStatus.CANCELLED: ReservationState.RELEASED,
}


async def held_reservations(
    session: AsyncSession, order_ids: Collection[UUID]
) -> list[OrderReservation]:
    """The reservations these locked orders still hold."""
    return list(
        await session.scalars(
            select(OrderReservation)
            .where(
                OrderReservation.order_id.in_(order_ids),
                OrderReservation.state == ReservationState.HELD.value,
            )
            .order_by(OrderReservation.id)
            .with_for_update()
        )
    )


async def settle_stock(
    session: AsyncSession,
    market: MarketStock,
    reservations: Iterable[OrderReservation],
    wanted: OrderStatus,
) -> None:
    """Deliver or give back held stock in the caller's transaction; other statuses keep it.

    The caller marks the reservations with `SETTLED[wanted]` afterwards, in its own scope.
    """
    if wanted not in SETTLED:
        return
    move = market.consume if wanted is OrderStatus.DELIVERED else market.release
    for supplier_id, lines in _lines_by_supplier(reservations):
        await move(supplier_id, lines, session=session)


def _lines_by_supplier(
    reservations: Iterable[OrderReservation],
) -> list[tuple[UUID, dict[UUID, int]]]:
    groups: dict[UUID, dict[UUID, int]] = {}
    for reservation in reservations:
        lines = groups.setdefault(reservation.supplier_org_id, {})
        lines[reservation.product_id] = lines.get(reservation.product_id, 0) + reservation.quantity
    return sorted(groups.items())
