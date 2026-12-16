"""Reading showcase requests: facts, items and keyset cursors."""

import base64
import binascii
from datetime import datetime
from decimal import Decimal
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.shop_bot.application.order_facts import OrderFacts, OrderLineFacts
from gorbusha.features.shop_bot.infrastructure.records import ShopOrder, ShopOrderItem


async def order_number(session: AsyncSession) -> str:
    value = await session.scalar(text("SELECT nextval('shop_order_number_seq')"))
    return f"БТ-{int(value):05d}"


async def order_facts(session: AsyncSession, order: ShopOrder) -> OrderFacts:
    items = list(
        await session.scalars(
            select(ShopOrderItem)
            .where(ShopOrderItem.order_id == order.id)
            .order_by(ShopOrderItem.created_at, ShopOrderItem.id)
        )
    )
    return order_of(order, items)


async def items_by_order(
    session: AsyncSession, order_ids: list[UUID]
) -> dict[UUID, list[ShopOrderItem]]:
    if not order_ids:
        return {}
    rows = list(
        await session.scalars(
            select(ShopOrderItem)
            .where(ShopOrderItem.order_id.in_(order_ids))
            .order_by(ShopOrderItem.created_at, ShopOrderItem.id)
        )
    )
    grouped: dict[UUID, list[ShopOrderItem]] = {}
    for row in rows:
        grouped.setdefault(row.order_id, []).append(row)
    return grouped


def order_of(order: ShopOrder, items: list[ShopOrderItem]) -> OrderFacts:
    return OrderFacts(
        id=order.id,
        number=order.number,
        status=order.status,
        customer_name=order.customer_name,
        customer_username=order.customer_username,
        phone=order.phone,
        telegram_user_id=order.telegram_user_id,
        address=order.address,
        comment=order.comment,
        total=Decimal(order.total),
        currency=order.currency,
        created_at=order.created_at,
        items=tuple(
            OrderLineFacts(item.sku, item.name, Decimal(item.price), item.quantity)
            for item in items
        ),
    )


def encode_cursor(order: ShopOrder) -> str:
    raw = f"{order.created_at.isoformat()}|{order.id}"
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def decode_cursor(value: str | None) -> tuple[datetime, UUID] | None:
    if not value:
        return None
    try:
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)).decode()
        at, order_id = raw.split("|", 1)
        return datetime.fromisoformat(at), UUID(order_id)
    except (ValueError, UnicodeDecodeError, binascii.Error) as error:
        raise AppError("shop_order_cursor_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error
