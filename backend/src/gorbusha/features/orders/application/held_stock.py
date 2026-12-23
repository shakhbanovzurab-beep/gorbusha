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
from gorbusha.features.orders.infrastructure.records import OrderDraftItem, OrderReservation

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
    for supplier_id, held in _by_supplier(reservations):
        lines, countries = units_of(held)
        await move(supplier_id, lines, countries=countries, session=session)


def units_of(
    lines: Iterable[OrderDraftItem | OrderReservation],
) -> tuple[dict[UUID, int], dict[UUID, dict[str, int]]]:
    """The units of every product, and the part of them ordered from each named country."""
    units: dict[UUID, int] = {}
    countries: dict[UUID, dict[str, int]] = {}
    for line in lines:
        units[line.product_id] = units.get(line.product_id, 0) + line.quantity
        if line.country is not None:
            named = countries.setdefault(line.product_id, {})
            named[line.country] = named.get(line.country, 0) + line.quantity
    return units, countries


def _by_supplier(
    reservations: Iterable[OrderReservation],
) -> list[tuple[UUID, list[OrderReservation]]]:
    groups: dict[UUID, list[OrderReservation]] = {}
    for reservation in reservations:
        groups.setdefault(reservation.supplier_org_id, []).append(reservation)
    return sorted(groups.items())
