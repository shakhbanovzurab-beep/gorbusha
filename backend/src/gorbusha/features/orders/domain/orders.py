"""The one order lifecycle and the rules each side follows (G2.1).

An order is created already `sent`, the draft being the editable stage. The supplier moves
it from sent to processing, packed and shipped. Either side may cancel before it ships.
The store or the supplier marks it delivered. A transition outside this graph is refused.
"""

from enum import StrEnum


class OrderStatus(StrEnum):
    """The canonical status seen by both projections."""

    SENT = "sent"
    PROCESSING = "processing"
    PACKED = "packed"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class ActorSide(StrEnum):
    """Who acts on an order."""

    STORE = "store"
    SUPPLIER = "supplier"
    SYSTEM = "system"


class OrderSource(StrEnum):
    """Where the store placed the order: its panel or the open API."""

    CABINET = "cabinet"
    API = "api"


class DraftStatus(StrEnum):
    """A draft is open until it is sent and split."""

    OPEN = "open"
    SENDING = "sending"
    SPLIT = "split"


class DeliveryKind(StrEnum):
    """How the store expects the goods."""

    PICKUP = "pickup"
    COURIER = "courier"
    TRANSPORT = "transport"


class PaymentStatus(StrEnum):
    """Informational payment state; no payment provider is attached."""

    PENDING = "pending"
    PAID = "paid"


class ReservationState(StrEnum):
    """What happened to the stock a sent order holds."""

    HELD = "held"
    CONSUMED = "consumed"
    RELEASED = "released"


MAX_QUANTITY = 9999
TERMINAL = frozenset({OrderStatus.DELIVERED, OrderStatus.CANCELLED})
# What a supplier may do next; a store may only receive a shipped order or cancel early.
SUPPLIER_NEXT: dict[OrderStatus, frozenset[OrderStatus]] = {
    OrderStatus.SENT: frozenset({OrderStatus.PROCESSING, OrderStatus.CANCELLED}),
    OrderStatus.PROCESSING: frozenset({OrderStatus.PACKED, OrderStatus.CANCELLED}),
    OrderStatus.PACKED: frozenset({OrderStatus.SHIPPED, OrderStatus.CANCELLED}),
    OrderStatus.SHIPPED: frozenset({OrderStatus.DELIVERED}),
    OrderStatus.DELIVERED: frozenset(),
    OrderStatus.CANCELLED: frozenset(),
}
STORE_NEXT: dict[OrderStatus, frozenset[OrderStatus]] = {
    OrderStatus.SENT: frozenset({OrderStatus.CANCELLED}),
    OrderStatus.PROCESSING: frozenset({OrderStatus.CANCELLED}),
    OrderStatus.PACKED: frozenset({OrderStatus.CANCELLED}),
    OrderStatus.SHIPPED: frozenset({OrderStatus.DELIVERED}),
    OrderStatus.DELIVERED: frozenset(),
    OrderStatus.CANCELLED: frozenset(),
}


def next_statuses(status: OrderStatus, side: ActorSide) -> frozenset[OrderStatus]:
    """What this side may do to the order now."""
    if side is ActorSide.SUPPLIER:
        return SUPPLIER_NEXT[status]
    if side is ActorSide.STORE:
        return STORE_NEXT[status]
    return frozenset()


def allows(status: OrderStatus, target: OrderStatus, side: ActorSide) -> bool:
    """Whether this side may move the order from status to target."""
    return target in next_statuses(status, side)


def clamps_quantity(quantity: int) -> int:
    """A line quantity is at least one and at most 9999."""
    return max(1, min(MAX_QUANTITY, int(quantity)))
