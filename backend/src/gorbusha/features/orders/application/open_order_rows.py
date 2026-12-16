"""Row, cursor and projection helpers of the open API's orders (G5.2)."""

import base64
import binascii
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import Row

from gorbusha.core.pagination.cursor import InvalidCursorError
from gorbusha.features.orders.application.facts import OrderFacts
from gorbusha.features.orders.contracts.open import OpenOrder
from gorbusha.features.orders.infrastructure.records import Order


def facts_of(facts: OrderFacts) -> OpenOrder:
    return OpenOrder(
        facts.id,
        facts.number,
        facts.store_id,
        facts.supplier_id,
        facts.status,
        facts.total,
        "RUB",
        facts.created_at,
        facts.updated_at,
    )


def order_of(row: Order, total: Decimal) -> OpenOrder:
    return OpenOrder(
        row.id,
        row.number,
        row.org_id,
        row.supplier_org_id,
        row.status,
        total,
        "RUB",
        row.created_at,
        row.updated_at,
    )


def encode_order(row: Order) -> str:
    raw = f"{row.created_at.isoformat()}|{row.id}"
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def encode_store(row: Row[tuple[object, ...]]) -> str:
    raw = f"{row.store_name}|{row.store_id}"
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def decode_cursor(value: str | None) -> tuple[Any, ...] | None:
    if not value:
        return None
    try:
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)).decode()
        left, right = raw.split("|", 1)
        try:
            return datetime.fromisoformat(left), UUID(right)
        except ValueError:
            return left, UUID(right)
    except (ValueError, UnicodeDecodeError, binascii.Error) as error:
        raise InvalidCursorError from error
