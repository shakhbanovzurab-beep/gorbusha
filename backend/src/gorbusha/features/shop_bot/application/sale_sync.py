"""Mirroring showcase requests into the store's sales section."""

from collections.abc import Sequence
from decimal import Decimal
from uuid import UUID

import structlog
from sqlalchemy import select

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.sales.contracts import (
    SaleChannel,
    SaleDraft,
    SaleLine,
    SaleStatus,
    request_hash,
)
from gorbusha.features.sales.contracts.open import OPEN_SALES
from gorbusha.features.shop_bot.infrastructure.records import ShopOrder, ShopOrderItem

log = structlog.stdlib.get_logger(__name__)
SALE_STATUS = {
    "new": SaleStatus.PENDING,
    "confirmed": SaleStatus.PENDING,
    "packed": SaleStatus.PENDING,
    "shipped": SaleStatus.PENDING,
    "done": SaleStatus.PAID,
    "cancelled": SaleStatus.REFUNDED,
}


class SaleSync:
    """Records every showcase request in the store's sales and keeps its status current."""

    def __init__(self, transactions: Transactions, ports: PortDirectory | None) -> None:
        self._transactions = transactions
        self._ports = ports

    async def record_for(self, account_id: UUID, order_id: UUID) -> None:
        """Record the committed order; a failure never loses the buyer's request."""
        if self._ports is None:
            return
        async with self._transactions.begin(
            TenancyScope(org_id=account_id), read_only=True
        ) as session:
            order = await session.get(ShopOrder, order_id)
            if order is None or order.account_id != account_id:
                return
            items = list(
                await session.scalars(
                    select(ShopOrderItem)
                    .where(ShopOrderItem.order_id == order_id)
                    .order_by(ShopOrderItem.created_at, ShopOrderItem.id)
                )
            )
        await self._record(account_id, order, items)

    async def _record(
        self, account_id: UUID, order: ShopOrder, items: Sequence[ShopOrderItem]
    ) -> None:
        try:
            sales = self._ports.get(OPEN_SALES) if self._ports is not None else None
        except LookupError:
            return
        if sales is None:
            return
        status = SALE_STATUS.get(order.status, SaleStatus.PENDING)
        draft = SaleDraft(
            external_id=f"shop-order:{order.id}",
            channel=SaleChannel.TELEGRAM,
            status=status,
            customer=order.customer_name[:200],
            lines=tuple(
                SaleLine(
                    sku=item.sku or "",
                    name=item.name[:300],
                    quantity=item.quantity,
                    price=Decimal(item.price),
                    cost=Decimal(item.cost),
                )
                for item in items
            ),
            bot_username=(order.bot_username or "telegram_bot")[:64],
            occurred_at=order.created_at,
            customer_phone=order.phone or None,
            customer_username=order.customer_username or None,
            customer_address=order.address or None,
        )
        try:
            digest = request_hash(draft)
            await sales.record(
                account_id, draft, f"shop-order:{order.id}:{status.value}:{digest[:16]}"
            )
        except Exception as error:  # noqa: BLE001 — заявка покупателя остаётся даже при сбое
            log.warning("Заявка не попала в продажи", error=str(error)[:200])
