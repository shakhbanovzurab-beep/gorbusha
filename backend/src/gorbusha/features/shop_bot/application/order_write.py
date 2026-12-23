"""Turning an open basket into a showcase request with current product data."""

from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime
from decimal import Decimal
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.contracts.prices import STORE_PRICES
from gorbusha.features.sales.contracts.prices import price_key
from gorbusha.features.shop_bot.application.customers import CustomerFacts
from gorbusha.features.shop_bot.application.order_facts import Checkout
from gorbusha.features.shop_bot.application.order_reads import order_number
from gorbusha.features.shop_bot.domain.products import ShopProduct
from gorbusha.features.shop_bot.infrastructure.records import (
    ShopCart,
    ShopCartItem,
    ShopOrder,
    ShopOrderItem,
)


async def at_current_prices(
    session: AsyncSession,
    ports: PortDirectory | None,
    account_id: UUID,
    products: Mapping[str, ShopProduct] | None,
) -> Mapping[str, ShopProduct] | None:
    """The basket's products at the store's prices as this transaction sees them.

    The products were read before the transaction. A markup or a price list committed since
    then found no request to reprice, so the request takes the new price here. The caller
    holds the account's trade lock, so the prices stay until the request is written.
    """
    if ports is None or not products:
        return products
    current = {
        price_key(item.sku): item
        for item in await ports.get(STORE_PRICES).current(session, account_id)
    }
    fresh: dict[str, ShopProduct] = {}
    for ref, product in products.items():
        price = current.get(price_key(product.sku))
        fresh[ref] = (
            product
            if price is None
            else replace(
                product,
                price=price.retail_price,
                cost=product.cost if price.purchase_price is None else price.purchase_price,
            )
        )
    return fresh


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
        customer_username=checkout.username[:64],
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
