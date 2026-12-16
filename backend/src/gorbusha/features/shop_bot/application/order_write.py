"""Turning an open basket into a showcase request with current product data."""

from collections.abc import Mapping
from datetime import datetime
from decimal import Decimal
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.features.orders.contracts.intake import OpenIncomingLine, OpenIncomingOrder
from gorbusha.features.shop_bot.application.catalog import ShopProduct
from gorbusha.features.shop_bot.application.customers import CustomerFacts
from gorbusha.features.shop_bot.application.order_facts import Checkout
from gorbusha.features.shop_bot.application.order_reads import order_number
from gorbusha.features.shop_bot.infrastructure.records import (
    ShopCart,
    ShopCartItem,
    ShopOrder,
    ShopOrderItem,
)


async def write_order(  # noqa: PLR0913 — the order, its buyer, checkout and live products
    session: AsyncSession,
    account_id: UUID,
    customer: CustomerFacts,
    checkout: Checkout,
    now: datetime,
    *,
    products: Mapping[str, ShopProduct] | None = None,
    bot_username: str = "telegram_bot",
) -> tuple[ShopOrder, list[ShopCartItem]]:
    """Take the open cart, turn it into an order and mark the cart ordered."""
    cart = await session.scalar(
        select(ShopCart)
        .where(
            ShopCart.account_id == account_id,
            ShopCart.customer_id == customer.id,
            ShopCart.status == "open",
        )
        .with_for_update()
    )
    if cart is None:
        raise AppError("shop_cart_empty", HTTPStatus.CONFLICT)
    items = list(await session.scalars(select(ShopCartItem).where(ShopCartItem.cart_id == cart.id)))
    if not items:
        raise AppError("shop_cart_empty", HTTPStatus.CONFLICT)
    priced = [_priced(item, products) for item in items]
    order = ShopOrder(
        id=new_id(),
        account_id=account_id,
        number=await order_number(session),
        customer_id=customer.id,
        status="new",
        customer_name=checkout.name[:120],
        phone=checkout.phone[:32],
        telegram_user_id=customer.telegram_user_id,
        bot_username=(bot_username or "telegram_bot")[:64],
        address=checkout.address[:500],
        comment=checkout.comment[:1000],
        total=sum((price * item.quantity for item, price, _, _ in priced), Decimal("0")),
        currency="RUB",
        created_at=now,
        updated_at=now,
    )
    session.add(order)
    await session.flush()
    for item, price, name, sku in priced:
        session.add(
            ShopOrderItem(
                id=new_id(),
                order_id=order.id,
                account_id=account_id,
                sku=sku,
                name=name,
                price=price,
                cost=_cost(item, products),
                quantity=item.quantity,
                currency="RUB",
                created_at=now,
            )
        )
    cart.status = "ordered"
    cart.updated_at = now
    await session.flush()
    return order, items


def _priced(
    item: ShopCartItem, products: Mapping[str, ShopProduct] | None
) -> tuple[ShopCartItem, Decimal, str, str]:
    product = None if products is None else products.get(item.ref)
    if product is None:
        return item, Decimal(item.price), item.name, item.sku
    if product.stock <= 0 or item.quantity > product.stock:
        raise AppError("shop_out_of_stock", HTTPStatus.CONFLICT)
    return item, Decimal(product.price), product.name, product.sku


def _cost(item: ShopCartItem, products: Mapping[str, ShopProduct] | None) -> Decimal:
    product = None if products is None else products.get(item.ref)
    return Decimal("0") if product is None else Decimal(product.cost)


def incoming_order(
    order: ShopOrder,
    items: list[ShopCartItem],
    shop_name: str,
    products: Mapping[str, ShopProduct] | None = None,
) -> OpenIncomingOrder:
    """The request as the platform's orders slice sees it."""
    return OpenIncomingOrder(
        customer_name=order.customer_name,
        phone=order.phone,
        address=order.address,
        comment=order.comment,
        total=Decimal(order.total),
        currency=order.currency,
        supplier_name=shop_name,
        created_at=order.created_at,
        lines=tuple(
            OpenIncomingLine(
                product_id=_uuid_or_new(item.ref),
                name=name,
                sku=sku,
                price=price,
                quantity=item.quantity,
                currency=item.currency,
            )
            for item, price, name, sku in (_priced(item, products) for item in items)
        ),
    )


def _uuid_or_new(value: str) -> UUID:
    try:
        return UUID(value)
    except ValueError:
        return new_id()
