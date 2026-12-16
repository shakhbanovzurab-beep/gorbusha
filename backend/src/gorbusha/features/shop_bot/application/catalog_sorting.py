"""Price sorting and opaque cursors for catalogue pages."""

import base64
import binascii
import json
from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from gorbusha.features.shop_bot.application.catalog import ShopProduct

MAX_CURSORS = 20
MAX_CURSOR_CHARS = 5000
PriceKey = tuple[Decimal, str, str, str]


def page_cursors(payload: dict[str, object]) -> list[str]:
    raw = payload.get("cursors")
    if not isinstance(raw, list):
        return []
    return bounded_cursors([item for item in raw if isinstance(item, str)])


def bounded_cursors(cursors: list[str]) -> list[str]:
    kept: list[str] = []
    size = 0
    for value in reversed(cursors):
        if len(kept) >= MAX_CURSORS:
            break
        if kept and size + len(value) > MAX_CURSOR_CHARS:
            break
        kept.append(value)
        size += len(value)
    return list(reversed(kept))


def price_key(item: ShopProduct) -> PriceKey:
    return item.price, item.name.casefold(), item.sku.casefold(), item.ref


def encode_price_cursor(item: ShopProduct) -> str:
    price, name, sku, ref = price_key(item)
    raw = json.dumps([str(price), name, sku, ref], ensure_ascii=False)
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def decode_price_cursor(value: str | None) -> PriceKey | None:
    if not value:
        return None
    try:
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)).decode()
        parsed = json.loads(raw)
        if (
            not isinstance(parsed, list)
            or len(parsed) != 4
            or not all(isinstance(part, str) for part in parsed)
        ):
            return None
        return Decimal(parsed[0]), parsed[1], parsed[2], parsed[3]
    except ValueError, InvalidOperation, binascii.Error:
        return None
