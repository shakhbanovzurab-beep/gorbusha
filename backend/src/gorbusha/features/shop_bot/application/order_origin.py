"""Showcase requests as the origin of the store's Telegram sales."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

import structlog
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.ids import new_id
from gorbusha.features.sales.contracts import SaleLine
from gorbusha.features.sales.contracts.prices import ProductPriceChange, price_key
from gorbusha.features.shop_bot.application.order_reads import items_by_order
from gorbusha.features.shop_bot.application.sale_sync import request_ids
from gorbusha.features.shop_bot.contracts.events import ShopOrderItemsChanged
from gorbusha.features.shop_bot.infrastructure.records import ShopOrder, ShopOrderItem

log = structlog.stdlib.get_logger(__name__)


class RequestOrigin:
    """Keeps the buyer's requests with the sales they became, in the sale's transaction."""

    def __init__(self, outbox: EventOutbox) -> None:
        self._outbox = outbox

    async def sales_deleted(
        self, session: AsyncSession, org_id: UUID, external_ids: tuple[str, ...]
    ) -> None:
        """Delete the requests behind the sales with their lines.

        A request left behind would write its sale again at its next change.
        """
        ids = request_ids(external_ids)
        if not ids:
            return
        found = await session.scalars(
            delete(ShopOrder)
            .where(ShopOrder.account_id == org_id, ShopOrder.id.in_(ids))
            .returning(ShopOrder.id)
        )
        # nosemgrep: len-all-count — строки вернул RETURNING самого удаления
        log.info("Заявки удалённых продаж удалены", requests=len(found.all()))

    async def sales_repriced(
        self,
        session: AsyncSession,
        org_id: UUID,
        external_ids: tuple[str, ...],
        changes: tuple[ProductPriceChange, ...],
    ) -> None:
        """Give the requests the prices of their sales: the buyer's list shows them."""
        prices = {price_key(change.sku): change for change in changes}
        orders = list(
            await session.scalars(
                select(ShopOrder)
                .where(ShopOrder.account_id == org_id, ShopOrder.id.in_(request_ids(external_ids)))
                .order_by(ShopOrder.id)
                .with_for_update()
            )
        )
        lines = await items_by_order(session, [order.id for order in orders])
        now = datetime.now(UTC)
        for order in orders:
            items = lines.get(order.id, [])
            for item in items:
                change = prices.get(price_key(item.sku))
                if change is None:
                    continue
                item.price = change.retail_price
                if change.purchase_price is not None:
                    item.cost = change.purchase_price
            order.total = sum((item.price * item.quantity for item in items), Decimal(0))
            order.updated_at = now
        await session.flush()

    async def sale_edited(
        self, session: AsyncSession, org_id: UUID, external_id: str, lines: tuple[SaleLine, ...]
    ) -> None:
        """Give the request the lines of its edited sale; the event tells the buyer."""
        order = await session.scalar(
            select(ShopOrder)
            .where(ShopOrder.account_id == org_id, ShopOrder.id.in_(request_ids((external_id,))))
            .with_for_update()
        )
        if order is None:
            return
        now = datetime.now(UTC)
        await session.execute(delete(ShopOrderItem).where(ShopOrderItem.order_id == order.id))
        session.add_all(
            ShopOrderItem(
                id=new_id(),
                order_id=order.id,
                account_id=org_id,
                sku=line.sku,
                name=line.name,
                price=line.price,
                cost=line.cost,
                quantity=line.quantity,
                currency=order.currency,
                created_at=now,
            )
            for line in lines
        )
        order.total = sum((line.price * line.quantity for line in lines), Decimal(0))
        order.updated_at = now
        await self._outbox.add(
            session,
            ShopOrderItemsChanged(org_id=org_id, order_id=order.id, total=order.total),
        )
        await session.flush()
