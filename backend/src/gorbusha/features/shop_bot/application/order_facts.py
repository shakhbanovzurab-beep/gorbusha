"""The value objects of showcase requests and checkout."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID


@dataclass(frozen=True, slots=True)
class OrderLineFacts:
    sku: str
    name: str
    price: Decimal
    quantity: int

    @property
    def total(self) -> Decimal:
        return self.price * self.quantity


@dataclass(frozen=True, slots=True)
class OrderFacts:
    id: UUID
    number: str
    status: str
    customer_name: str
    customer_username: str
    phone: str
    telegram_user_id: int
    address: str
    comment: str
    total: Decimal
    currency: str
    created_at: datetime
    items: tuple[OrderLineFacts, ...]


@dataclass(frozen=True, slots=True)
class OrderPage:
    items: tuple[OrderFacts, ...]
    next_cursor: str | None


@dataclass(frozen=True, slots=True)
class Checkout:
    """What the buyer typed before the request is created."""

    name: str
    phone: str
    address: str
    username: str = ""
    comment: str = ""
