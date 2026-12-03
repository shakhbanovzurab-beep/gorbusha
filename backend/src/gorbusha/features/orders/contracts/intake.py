"""Orders intake from the public showcase (`shop_bot` -> `orders`).

The showcase takes a request from a buyer and stores it in its own tables. The platform's
«Продажи -> API» list reads this projection as an order, so the manager works in one place
and the buyer's chat stays a conversation, not a manager inbox.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from gorbusha.core.kernel.homes import Home
from gorbusha.core.ports.keys import PortKey


@dataclass(frozen=True, slots=True)
class OpenIncomingLine:
    """One line of a buyer's request as the platform's order sees it."""

    product_id: UUID
    name: str
    sku: str
    price: Decimal
    quantity: int
    currency: str


@dataclass(frozen=True, slots=True)
class OpenIncomingOrder:
    """A buyer's request, projected into the platform's API source."""

    customer_name: str
    phone: str
    address: str
    comment: str
    total: Decimal
    currency: str
    supplier_name: str
    created_at: datetime
    lines: tuple[OpenIncomingLine, ...]


class OrderIntake(Protocol):
    """Records a request from the public showcase as a platform order."""

    async def record(self, home: Home, org_id: UUID, order: OpenIncomingOrder) -> UUID:
        """Write the order and its lines, and return the order id."""
        ...


ORDER_INTAKE: PortKey[OrderIntake] = PortKey("orders.intake")
