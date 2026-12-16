"""The buyer's basket inside one account's showcase."""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.shop_bot.application.catalog import ShopProduct
from gorbusha.features.shop_bot.domain.shop import CartLine
from gorbusha.features.shop_bot.domain.shop import quantity as clamp_quantity
from gorbusha.features.shop_bot.infrastructure.records import ShopCart, ShopCartItem


@dataclass(frozen=True, slots=True)
class CartChange:
    """The line quantity after a change, whether stock capped it and the available stock."""

    quantity: int
    limited: bool = False
    available: int | None = None


class Carts:
    """One open cart per customer; additions merge by the product reference."""

    def __init__(self, transactions: Transactions) -> None:
        self._transactions = transactions

    async def open_cart(self, account_id: UUID, customer_id: UUID) -> UUID:
        async with self._transactions.begin(TenancyScope(org_id=account_id)) as session:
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
        account_id: UUID,
        customer_id: UUID,
        product: ShopProduct,
        amount: int = 1,
    ) -> CartChange:
        stock = max(0, product.stock)
        async with self._transactions.begin(TenancyScope(org_id=account_id)) as session:
            cart = await self._open(session, account_id, customer_id)
            item = await session.scalar(
                select(ShopCartItem).where(
                    ShopCartItem.cart_id == cart.id, ShopCartItem.ref == product.ref
                )
            )
            current = item.quantity if item is not None else 0
            wanted = current + amount
            target = min(wanted, stock)
            limited = wanted > stock
            now = datetime.now(UTC)
            if item is None:
                if target > 0:
                    session.add(
                        ShopCartItem(
                            id=new_id(),
                            cart_id=cart.id,
                            account_id=account_id,
                            ref=product.ref,
                            sku=product.sku,
                            name=product.name,
                            price=product.price,
                            quantity=clamp_quantity(target),
                            currency=product.currency,
                            created_at=now,
                            updated_at=now,
                        )
                    )
            elif target <= 0:
                await session.delete(item)
            else:
                item.quantity = clamp_quantity(target)
                item.price = product.price
                item.name = product.name
                item.sku = product.sku
                item.updated_at = now
            cart.updated_at = now
            return CartChange(target, limited, stock)

    async def lines(self, account_id: UUID, customer_id: UUID) -> tuple[CartLine, ...]:
        async with self._transactions.begin(
            TenancyScope(org_id=account_id), read_only=True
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
        self,
        account_id: UUID,
        customer_id: UUID,
        item_id: UUID,
        delta: int,
        *,
        max_quantity: int | None = None,
    ) -> CartChange:
        available = None if max_quantity is None else max(0, max_quantity)
        async with self._transactions.begin(TenancyScope(org_id=account_id)) as session:
            cart = await self._open(session, account_id, customer_id)
            item = await session.get(ShopCartItem, item_id, with_for_update=True)
            if item is None or item.cart_id != cart.id:
                raise AppError("shop_cart_item_not_found", HTTPStatus.NOT_FOUND)
            wanted = item.quantity + delta
            limited = False
            if wanted <= 0:
                await session.delete(item)
                quantity = 0
            else:
                target = wanted
                if available is not None and target > available:
                    target = available
                    limited = True
                if target <= 0:
                    await session.delete(item)
                    quantity = 0
                else:
                    item.quantity = clamp_quantity(target)
                    item.updated_at = datetime.now(UTC)
                    quantity = item.quantity
            cart.updated_at = datetime.now(UTC)
            return CartChange(quantity, limited, available)

    async def clear(self, account_id: UUID, customer_id: UUID) -> None:
        async with self._transactions.begin(TenancyScope(org_id=account_id)) as session:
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
