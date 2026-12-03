"""The buyer's favorites inside one account's showcase."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import delete, select

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.shop_bot.application.catalog import ShopProduct
from gorbusha.features.shop_bot.infrastructure.records import ShopFavorite


class Favorites:
    """One row per buyer and good; a repeat changes nothing but the snapshot."""

    def __init__(self, transactions: HomeTransactions) -> None:
        self._transactions = transactions

    async def add(
        self, home: Home, account_id: UUID, customer_id: UUID, product: ShopProduct
    ) -> None:
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(home, org_id=account_id)) as session:
            row = await session.scalar(
                select(ShopFavorite).where(
                    ShopFavorite.customer_id == customer_id,
                    ShopFavorite.ref == product.ref,
                )
            )
            if row is None:
                row = ShopFavorite(
                    id=new_id(),
                    account_id=account_id,
                    customer_id=customer_id,
                    ref=product.ref,
                    sku=product.sku,
                    name=product.name,
                    price=product.price,
                    currency=product.currency,
                    created_at=now,
                )
                session.add(row)
            else:
                row.sku = product.sku
                row.name = product.name
                row.price = product.price
                row.currency = product.currency

    async def remove(self, home: Home, account_id: UUID, customer_id: UUID, ref: str) -> None:
        async with self._transactions.begin(TenancyScope(home, org_id=account_id)) as session:
            await session.execute(
                delete(ShopFavorite).where(
                    ShopFavorite.customer_id == customer_id,
                    ShopFavorite.ref == ref,
                )
            )

    async def has(self, home: Home, account_id: UUID, customer_id: UUID, ref: str) -> bool:
        async with self._transactions.begin(
            TenancyScope(home, org_id=account_id), read_only=True
        ) as session:
            return (
                await session.scalar(
                    select(ShopFavorite.id).where(
                        ShopFavorite.customer_id == customer_id,
                        ShopFavorite.ref == ref,
                    )
                )
            ) is not None

    async def list(
        self, home: Home, account_id: UUID, customer_id: UUID
    ) -> tuple[ShopProduct, ...]:
        async with self._transactions.begin(
            TenancyScope(home, org_id=account_id), read_only=True
        ) as session:
            rows = list(
                await session.scalars(
                    select(ShopFavorite)
                    .where(ShopFavorite.customer_id == customer_id)
                    .order_by(ShopFavorite.created_at, ShopFavorite.id)
                )
            )
        return tuple(
            ShopProduct(
                ref=row.ref,
                name=row.name,
                sku=row.sku,
                brand="",
                category="",
                price=row.price,
                stock=0,
                currency=row.currency,
            )
            for row in rows
        )
