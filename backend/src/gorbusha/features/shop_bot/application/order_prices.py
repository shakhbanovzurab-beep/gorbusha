"""Keeping open Telegram requests and their sales at the store's current retail price."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.contracts.prices import ProductPriceChange
from gorbusha.features.shop_bot.application.sale_sync import SaleSync
from gorbusha.features.shop_bot.infrastructure.records import ShopOrder, ShopOrderItem

OPEN_ORDER_STATUSES = ("new", "confirmed", "packed", "shipped")


class OrderPriceSync:
    """Updates pending requests by SKU and re-records their pending Telegram sales."""

    def __init__(self, transactions: Transactions, ports: PortDirectory) -> None:
        self._transactions = transactions
        self._sales = SaleSync(ports)

    async def product_prices_changed(
        self, org_id: UUID, changes: tuple[ProductPriceChange, ...]
    ) -> None:
        """Apply new retail and purchase prices to open requests of one store."""
        by_sku = {_key(change.sku): change for change in changes if _key(change.sku)}
        if not by_sku:
            return
        now = datetime.now(UTC)
        changed: set[UUID] = set()
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            rows = (
                await session.execute(
                    select(ShopOrder, ShopOrderItem)
                    .join(ShopOrderItem, ShopOrderItem.order_id == ShopOrder.id)
                    .where(
                        ShopOrder.account_id == org_id,
                        ShopOrder.status.in_(OPEN_ORDER_STATUSES),
                    )
                    .order_by(ShopOrder.id, ShopOrderItem.id)
                    .with_for_update()
                )
            ).all()
            if not rows:
                return
            orders: dict[UUID, ShopOrder] = {}
            items: dict[UUID, list[ShopOrderItem]] = {}
            for order, item in rows:
                orders[order.id] = order
                items.setdefault(order.id, []).append(item)
                change = by_sku.get(_key(item.sku))
                if change is None:
                    continue
                item.price = change.retail_price
                item.cost = change.purchase_price
                changed.add(order.id)
            for order_id in changed:
                order = orders[order_id]
                order.total = sum(
                    (Decimal(item.price) * item.quantity for item in items[order_id]),
                    Decimal("0"),
                )
                order.updated_at = now
            await session.flush()
            for order_id in sorted(changed):
                await self._sales.record(session, orders[order_id])


def _key(sku: str) -> str:
    return sku.strip().casefold()
