"""Pure rules of the Telegram showcase: statuses, money and checkout fields."""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

MAX_QUANTITY = 9999
STATUS_LABELS = {
    "new": "новая",
    "confirmed": "в работе",
    "packed": "собран",
    "shipped": "отправлен",
    "done": "доставлен",
    "cancelled": "отменён",
}
# The platform's order statuses as the showcase's buyer sees them.
PLATFORM_STATUS = {
    "sent": "new",
    "processing": "confirmed",
    "packed": "packed",
    "shipped": "shipped",
    "delivered": "done",
    "cancelled": "cancelled",
}
NEXT_STATUS = {
    "new": "confirmed",
    "confirmed": "packed",
    "packed": "shipped",
    "shipped": "done",
}


class OrderStatus(StrEnum):
    NEW = "new"
    CONFIRMED = "confirmed"
    PACKED = "packed"
    SHIPPED = "shipped"
    DONE = "done"
    CANCELLED = "cancelled"


@dataclass(frozen=True, slots=True)
class CartLine:
    """One basket line as the showcase renders it."""

    id: str
    ref: str
    sku: str
    name: str
    price: Decimal
    quantity: int

    @property
    def total(self) -> Decimal:
        return self.price * self.quantity


def cart_total(lines: tuple[CartLine, ...]) -> Decimal:
    return sum((line.total for line in lines), Decimal("0"))


def money(value: Decimal) -> str:
    """Russian money without a currency: 74 990 or 74 990,50."""
    text = f"{value:,.2f}".replace(",", " ").replace(".", ",")
    return text[:-3] if text.endswith(",00") else text


def quantity(value: int) -> int:
    return max(1, min(value, MAX_QUANTITY))


def next_status(status: str) -> str | None:
    return NEXT_STATUS.get(status)


def may_cancel(status: str) -> bool:
    return status not in {OrderStatus.DONE, OrderStatus.CANCELLED}


def status_label(status: str) -> str:
    return STATUS_LABELS.get(status, status)


def clean_name(value: str) -> str:
    return " ".join(value.split())[:120]


def clean_phone(value: str) -> str:
    """Keep digits and the leading plus; a phone must have at least five digits."""
    text = value.strip()
    plus = text.startswith("+")
    digits = "".join(char for char in text if char.isdigit())
    if len(digits) < 5:
        raise ValueError("phone")
    return ("+" if plus else "") + digits[:32]


def clean_username(value: str) -> str:
    """A Telegram username without the leading @ and without spaces."""
    text = value.strip().lstrip("@").strip()
    if not 1 <= len(text) <= 64 or any(char.isspace() for char in text):
        raise ValueError("username")
    return text


def clean_text(value: str, limit: int) -> str:
    return " ".join(value.split())[:limit]
