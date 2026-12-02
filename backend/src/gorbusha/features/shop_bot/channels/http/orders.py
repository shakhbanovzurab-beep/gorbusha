"""The cabinet's list and movement of showcase requests (`/v1/shop-bot/orders`)."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.shop_bot.application.orders import (
    OrderFacts,
    OrderLineFacts,
    ShopOrders,
)
from gorbusha.features.shop_bot.application.screens import status_message
from gorbusha.features.shop_bot.channels.http.access import ShopAccess, require_shop
from gorbusha.features.shop_bot.contracts.bot import BOT_SENDER, BotTarget
from gorbusha.features.workspaces.contracts import Permission


class ShopOrderLineOut(BaseModel):
    sku: str
    name: str
    price: Decimal
    quantity: int
    total: Decimal


class ShopOrderOut(BaseModel):
    id: UUID
    number: str
    status: str
    customer_name: str
    phone: str
    telegram_user_id: int
    address: str
    comment: str
    total: Decimal
    currency: str
    created_at: datetime
    items: list[ShopOrderLineOut]


class ShopOrderPageOut(BaseModel):
    items: list[ShopOrderOut]
    next_cursor: str | None


class ShopStatusIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Annotated[str, Field(min_length=1, max_length=32)]


def shop_order_out(facts: OrderFacts) -> ShopOrderOut:
    return ShopOrderOut(
        id=facts.id,
        number=facts.number,
        status=facts.status,
        customer_name=facts.customer_name,
        phone=facts.phone,
        telegram_user_id=facts.telegram_user_id,
        address=facts.address,
        comment=facts.comment,
        total=facts.total,
        currency=facts.currency,
        created_at=facts.created_at,
        items=[_line(item) for item in facts.items],
    )


def _line(item: OrderLineFacts) -> ShopOrderLineOut:
    return ShopOrderLineOut(
        sku=item.sku,
        name=item.name,
        price=item.price,
        quantity=item.quantity,
        total=item.total,
    )


def build_orders_router(
    orders: ShopOrders, transactions: HomeTransactions, ports: PortDirectory
) -> APIRouter:
    router = APIRouter(prefix="/v1/shop-bot/orders", tags=["shop-bot"])
    dependency = require_shop(transactions, ports, Permission.ORDERS)

    @router.get("")
    async def list_orders(
        access: Annotated[ShopAccess, Depends(dependency)],
        status: Annotated[str | None, Query(max_length=32)] = None,
        cursor: Annotated[str | None, Query(max_length=512)] = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 50,
    ) -> ShopOrderPageOut:
        page = await orders.list(
            access.home,
            access.account_id,
            status=status,
            cursor=cursor,
            limit=limit,
        )
        return ShopOrderPageOut(
            items=[shop_order_out(item) for item in page.items],
            next_cursor=page.next_cursor,
        )

    @router.get("/{order_id}")
    async def read_order(
        access: Annotated[ShopAccess, Depends(dependency)], order_id: UUID
    ) -> ShopOrderOut:
        return shop_order_out(await orders.get(access.home, access.account_id, order_id))

    @router.patch("/{order_id}")
    async def change_status(
        access: Annotated[ShopAccess, Depends(dependency)],
        order_id: UUID,
        body: ShopStatusIn,
    ) -> ShopOrderOut:
        before = await orders.get(access.home, access.account_id, order_id)
        after = await orders.change_status(access.home, access.account_id, order_id, body.status)
        if after.status != before.status:
            sender = ports.get(BOT_SENDER)
            await sender.send(
                BotTarget(access.home, access.account_id, after.telegram_user_id),
                status_message(after),
            )
        return shop_order_out(after)

    return router
