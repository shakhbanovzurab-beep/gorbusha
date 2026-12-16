"""The store's delivered order lines for the inventory slice (G11.1).

The reader aggregates in PostgreSQL: one row per product, the latest delivered line's
name, SKU, supplier and price, and the total delivered quantity. A store with many orders
therefore sends one row per product to the read model, not one per order line.
"""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.orders.contracts.inventory import PurchaseLine, StorePurchases
from gorbusha.features.orders.infrastructure.records import Order, OrderItem


class StorePurchasesReader(StorePurchases):
    """Reads the database; the inventory transaction carries the store's scope."""

    async def delivered_lines(
        self, session: AsyncSession, store_org_id: UUID
    ) -> tuple[PurchaseLine, ...]:
        ranked = (
            select(
                OrderItem.product_id.label("product_id"),
                OrderItem.sku.label("sku"),
                OrderItem.name.label("name"),
                Order.supplier_name.label("supplier_name"),
                func.sum(OrderItem.quantity)
                .over(partition_by=OrderItem.product_id)
                .label("purchased"),
                OrderItem.price.label("price"),
                Order.updated_at.label("delivered_at"),
                func.row_number()
                .over(
                    partition_by=OrderItem.product_id,
                    order_by=(
                        Order.updated_at.desc(),
                        Order.id.desc(),
                        OrderItem.created_at.desc(),
                        OrderItem.id.desc(),
                    ),
                )
                .label("rank"),
            )
            .join(Order, Order.id == OrderItem.order_id)
            .where(
                Order.org_id == store_org_id,
                Order.store_deleted_at.is_(None),
                Order.status == "delivered",
            )
            .subquery()
        )
        rows = (
            await session.execute(
                select(ranked).where(ranked.c.rank == 1).order_by(ranked.c.product_id)
            )
        ).all()
        return tuple(
            PurchaseLine(
                product_id=row.product_id,
                sku=row.sku,
                name=row.name,
                supplier_name=row.supplier_name,
                quantity=int(row.purchased),
                price=row.price,
                delivered_at=row.delivered_at,
            )
            for row in rows
        )


STORE_PURCHASES_READER = StorePurchasesReader()
