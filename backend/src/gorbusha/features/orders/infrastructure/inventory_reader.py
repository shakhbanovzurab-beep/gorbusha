"""The store's delivered order lines for the inventory slice (G11.1).

The reader aggregates in PostgreSQL: one row per product, the latest delivered line's
name, SKU, supplier and price, and the total delivered quantity. A store with many orders
therefore sends one row per product to the read model, not one per order line.
"""

from typing import Final
from uuid import UUID

from sqlalchemy import func, literal, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.catalog.contracts.supply import good_id
from gorbusha.features.orders.contracts.inventory import (
    OpenPurchase,
    OrderedLine,
    PurchaseLine,
    StorePurchases,
)
from gorbusha.features.orders.domain.orders import DraftStatus, OrderStatus
from gorbusha.features.orders.infrastructure.records import (
    Order,
    OrderDraft,
    OrderDraftItem,
    OrderItem,
)

ON_THE_WAY: Final = (
    OrderStatus.SENT.value,
    OrderStatus.PROCESSING.value,
    OrderStatus.PACKED.value,
    OrderStatus.SHIPPED.value,
)


class StorePurchasesReader(StorePurchases):
    """Reads the database; the inventory transaction carries the store's scope."""

    async def delivered_lines(
        self, session: AsyncSession, store_org_id: UUID
    ) -> tuple[PurchaseLine, ...]:
        ranked = (
            select(
                OrderItem.product_id.label("product_id"),
                OrderItem.country.label("country"),
                OrderItem.sku.label("sku"),
                OrderItem.name.label("name"),
                Order.supplier_name.label("supplier_name"),
                func.sum(OrderItem.quantity)
                .over(partition_by=(OrderItem.product_id, OrderItem.country))
                .label("purchased"),
                OrderItem.price.label("price"),
                Order.updated_at.label("delivered_at"),
                func.row_number()
                .over(
                    partition_by=(OrderItem.product_id, OrderItem.country),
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
                select(ranked)
                .where(ranked.c.rank == 1)
                .order_by(ranked.c.product_id, ranked.c.country)
            )
        ).all()
        return tuple(
            PurchaseLine(
                product_id=good_id(row.product_id, row.country),
                sku=_sku_of(row.sku, row.country),
                name=row.name,
                supplier_name=row.supplier_name,
                quantity=int(row.purchased),
                price=row.price,
                delivered_at=row.delivered_at,
                country=row.country or "",
            )
            for row in rows
        )

    async def open_purchases(
        self, session: AsyncSession, store_org_id: UUID
    ) -> tuple[OpenPurchase, ...]:
        ordered = (
            select(
                OrderItem.product_id.label("product_id"),
                OrderItem.country.label("country"),
                OrderItem.quantity.label("incoming"),
                literal(0).label("drafted"),
            )
            .join(Order, Order.id == OrderItem.order_id)
            .where(Order.org_id == store_org_id, Order.status.in_(ON_THE_WAY))
        )
        drafted = (
            select(
                OrderDraftItem.product_id,
                OrderDraftItem.country,
                literal(0),
                OrderDraftItem.quantity,
            )
            .join(OrderDraft, OrderDraft.id == OrderDraftItem.draft_id)
            .where(
                OrderDraft.org_id == store_org_id,
                OrderDraft.status == DraftStatus.OPEN.value,
            )
        )
        lines = union_all(ordered, drafted).subquery()
        rows = await session.execute(
            select(
                lines.c.product_id,
                lines.c.country,
                func.sum(lines.c.incoming),
                func.sum(lines.c.drafted),
            )
            .group_by(lines.c.product_id, lines.c.country)
            .order_by(lines.c.product_id, lines.c.country)
        )
        return tuple(
            OpenPurchase(good_id(product_id, country), int(incoming), int(in_draft))
            for product_id, country, incoming, in_draft in rows
        )

    async def order_lines(
        self, session: AsyncSession, store_org_id: UUID, order_id: UUID
    ) -> tuple[OrderedLine, ...]:
        rows = await session.execute(
            select(OrderItem.product_id, OrderItem.country, func.sum(OrderItem.quantity))
            .join(Order, Order.id == OrderItem.order_id)
            .where(
                Order.org_id == store_org_id,
                Order.id == order_id,
                Order.status != OrderStatus.CANCELLED.value,
            )
            .group_by(OrderItem.product_id, OrderItem.country)
            .order_by(OrderItem.product_id, OrderItem.country)
        )
        return tuple(
            OrderedLine(good_id(product_id, country), int(quantity), product_id)
            for product_id, country, quantity in rows
        )


def _sku_of(sku: str | None, country: str | None) -> str | None:
    """The SKU the store sells the good by: a supplier often has one for every country.

    Sales are counted by SKU, so two countries under one SKU would each lose the other's sales.
    """
    return f"{sku}-{country}" if sku and country else sku


STORE_PURCHASES_READER = StorePurchasesReader()
