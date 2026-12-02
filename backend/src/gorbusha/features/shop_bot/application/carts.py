"""The buyer's basket inside one account's showcase."""

from datetime import UTC, datetime
from decimal import Decimal
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.shop_bot.application.catalog import ShopProduct
from gorbusha.features.shop_bot.domain.shop import CartLine
from gorbusha.features.shop_bot.domain.shop import quantity as clamp_quantity
from gorbusha.features.shop_bot.infrastructure.records import ShopCart, ShopCartItem


class Carts:
    """One open cart per customer; additions merge by the product reference."""

    def __init__(self, transactions: HomeTransactions) -> None:
        self._transactions = transactions

    async def open_cart(self, home: Home, account_id: UUID, customer_id: UUID) -> UUID:
        async with self._transactions.begin(TenancyScope(home, org_id=account_id)) as session:
            cart = await session.scalar(
                select(ShopCart).where(
                    ShopCart.account_id == account_id,
                    ShopCart.customer_id == customer_id,
                    ShopCart.status == "open",
                )
            )
            if cart is None:
                cart = ShopCart(
                    id=new_id(),
                    account_id=account_id,
                    customer_id=customer_id,
                    created_at=datetime.now(UTC),
                    updated_at=datetime.now(UTC),
                )
                session.add(cart)
                await session.flush()
            return cart.id

    async def add(
        self,
        home: Home,
        account_id: UUID,
        customer_id: UUID,
        product: ShopProduct,
        amount: int = 1,
    ) -> None:
        if product.stock <= 0:
            raise AppError("shop_out_of_stock", HTTPStatus.CONFLICT)
        async with self._transactions.begin(TenancyScope(home, org_id=account_id)) as session:
            cart = await self._open(session, account_id, customer_id)
            item = await session.scalar(
                select(ShopCartItem).where(
                    ShopCartItem.cart_id == cart.id, ShopCartItem.ref == product.ref
                )
            )
            if item is None:
                item = ShopCartItem(
                    id=new_id(),
                    cart_id=cart.id,
                    account_id=account_id,
                    ref=product.ref,
                    sku=product.sku,
                    name=product.name,
                    price=product.price,
                    quantity=clamp_quantity(amount),
                    currency=product.currency,
                    created_at=datetime.now(UTC),
                    updated_at=datetime.now(UTC),
                )
                session.add(item)
            else:
                item.quantity = min(clamp_quantity(item.quantity + amount), product.stock)
                item.price = product.price
                item.name = product.name
                item.updated_at = datetime.now(UTC)
            cart.updated_at = datetime.now(UTC)

    async def lines(self, home: Home, account_id: UUID, customer_id: UUID) -> tuple[CartLine, ...]:
        async with self._transactions.begin(
            TenancyScope(home, org_id=account_id), read_only=True
        ) as session:
            cart = await session.scalar(
                select(ShopCart).where(
                    ShopCart.account_id == account_id,
                    ShopCart.customer_id == customer_id,
                    ShopCart.status == "open",
                )
            )
            if cart is None:
                return ()
            rows = list(
                await session.scalars(
                    select(ShopCartItem)
                    .where(ShopCartItem.cart_id == cart.id)
                    .order_by(ShopCartItem.created_at, ShopCartItem.id)
                )
            )
        return tuple(_line(row) for row in rows)

    async def change(
        self, home: Home, account_id: UUID, customer_id: UUID, item_id: UUID, delta: int
    ) -> None:
        async with self._transactions.begin(TenancyScope(home, org_id=account_id)) as session:
            cart = await self._open(session, account_id, customer_id)
            item = await session.get(ShopCartItem, item_id, with_for_update=True)
            if item is None or item.cart_id != cart.id:
                raise AppError("shop_cart_item_not_found", HTTPStatus.NOT_FOUND)
            value = item.quantity + delta
            if value <= 0:
                await session.delete(item)
            else:
                item.quantity = clamp_quantity(value)
                item.updated_at = datetime.now(UTC)
            cart.updated_at = datetime.now(UTC)

    async def clear(self, home: Home, account_id: UUID, customer_id: UUID) -> None:
        async with self._transactions.begin(TenancyScope(home, org_id=account_id)) as session:
            cart = await session.scalar(
                select(ShopCart).where(
                    ShopCart.account_id == account_id,
                    ShopCart.customer_id == customer_id,
                    ShopCart.status == "open",
                )
            )
            if cart is not None:
                await session.execute(delete(ShopCartItem).where(ShopCartItem.cart_id == cart.id))

    async def _open(self, session: AsyncSession, account_id: UUID, customer_id: UUID) -> ShopCart:
        cart = await session.scalar(
            select(ShopCart)
            .where(
                ShopCart.account_id == account_id,
                ShopCart.customer_id == customer_id,
                ShopCart.status == "open",
            )
            .with_for_update()
        )
        if cart is None:
            cart = ShopCart(
                id=new_id(),
                account_id=account_id,
                customer_id=customer_id,
                created_at=datetime.now(UTC),
                updated_at=datetime.now(UTC),
            )
            session.add(cart)
            await session.flush()
        return cart


def _line(row: ShopCartItem) -> CartLine:
    return CartLine(
        id=str(row.id),
        ref=row.ref,
        sku=row.sku,
        name=row.name,
        price=Decimal(row.price),
        quantity=row.quantity,
    )
