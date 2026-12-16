"""The sale's channels, statuses and money (G3.1)."""

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum


class SaleChannel(StrEnum):
    TELEGRAM = "telegram"
    SITE = "site"
    RETAIL = "retail"
    API = "api"
    MANUAL = "manual"


class SaleStatus(StrEnum):
    PAID = "paid"
    PENDING = "pending"
    REFUNDED = "refunded"


@dataclass(frozen=True, slots=True)
class SaleLine:
    """One line of an incoming sale."""

    sku: str
    name: str
    quantity: int
    price: Decimal
    cost: Decimal


@dataclass(frozen=True, slots=True)
class SaleDraft:
    """A sale as an external channel sends it."""

    external_id: str
    channel: SaleChannel
    status: SaleStatus
    customer: str
    lines: tuple[SaleLine, ...]
    bot_username: str | None = None
    manager: str | None = None
    occurred_at: datetime | None = None
    customer_phone: str | None = None
    customer_username: str | None = None
    customer_address: str | None = None


def total_of(lines: tuple[SaleLine, ...]) -> Decimal:
    return sum((line.price * line.quantity for line in lines), Decimal("0"))


def cost_of(lines: tuple[SaleLine, ...]) -> Decimal:
    return sum((line.cost * line.quantity for line in lines), Decimal("0"))


def margin_of(lines: tuple[SaleLine, ...]) -> Decimal:
    return total_of(lines) - cost_of(lines)


def request_hash(draft: SaleDraft) -> str:
    """A stable digest of the sale's money-relevant payload."""
    payload = {
        "external_id": draft.external_id,
        "channel": draft.channel.value,
        "status": draft.status.value,
        "customer": draft.customer.strip(),
        "bot_username": draft.bot_username,
        "manager": draft.manager,
        "occurred_at": None if draft.occurred_at is None else draft.occurred_at.isoformat(),
        "lines": [
            {
                "sku": line.sku.strip(),
                "name": line.name.strip(),
                "quantity": line.quantity,
                "price": format(line.price.normalize(), "f"),
                "cost": format(line.cost.normalize(), "f"),
            }
            for line in draft.lines
        ],
    }
    # Optional buyer contacts are omitted when empty so hashes of legacy payloads do not change.
    for field, value in (
        ("customer_phone", draft.customer_phone),
        ("customer_username", draft.customer_username),
        ("customer_address", draft.customer_address),
    ):
        optional = _optional(value)
        if optional is not None:
            payload[field] = optional
    encoded = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


def _optional(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    return text or None
