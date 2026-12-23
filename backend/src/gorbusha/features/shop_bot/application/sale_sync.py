"""Mirroring showcase requests into the store's sales section."""

from decimal import Decimal
from typing import Final
from uuid import UUID

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.sales.contracts import (
    SaleChannel,
    SaleDraft,
    SaleLine,
    SaleStatus,
    request_hash,
)
from gorbusha.features.sales.contracts.open import OPEN_SALES, OpenSales
from gorbusha.features.shop_bot.infrastructure.records import ShopOrder, ShopOrderItem

log = structlog.stdlib.get_logger(__name__)
# Имя продажи заявки во внешнем ключе: по нему продажа и находит свою заявку.
EXTERNAL_PREFIX: Final = "shop-order:"
SALE_STATUS = {
    "new": SaleStatus.PENDING,
    "confirmed": SaleStatus.PENDING,
    "packed": SaleStatus.PENDING,
    "shipped": SaleStatus.PENDING,
    "done": SaleStatus.PAID,
    "cancelled": SaleStatus.REFUNDED,
}


class SaleSync:
    """Records every showcase request in the store's sales and keeps its status current.

    The sale is written in the request's own transaction: a request without its sale, or a
    sale behind its request's status, cannot be left by a failure in between.
    """

    def __init__(self, ports: PortDirectory | None) -> None:
        self._ports = ports

    async def record(self, session: AsyncSession, order: ShopOrder) -> None:
        """Mirror the request as it stands in this transaction.

        A request the sales section refuses stays with the store: the buyer's order is worth
        more than its mirror. The refusal comes before any write, so the transaction goes on.
        """
        sales = self._open_sales()
        if sales is None:
            return
        items = await session.scalars(
            select(ShopOrderItem)
            .where(ShopOrderItem.order_id == order.id)
            .order_by(ShopOrderItem.created_at, ShopOrderItem.id)
        )
        draft = _draft(order, tuple(items))
        key = f"{EXTERNAL_PREFIX}{order.id}:{draft.status.value}:{request_hash(draft)[:16]}"
        try:
            await sales.record(order.account_id, draft, key, session=session)
        except AppError as error:
            log.error("Заявка не принята в продажи", order_id=str(order.id), code=error.code)

    def _open_sales(self) -> OpenSales | None:
        if self._ports is None:
            return None
        try:
            return self._ports.get(OPEN_SALES)
        except LookupError:
            return None


def request_ids(external_ids: tuple[str, ...]) -> tuple[UUID, ...]:
    """The requests these sales were written from; sales of other channels are left out."""
    found: list[UUID] = []
    for name in external_ids:
        if name.startswith(EXTERNAL_PREFIX):
            try:
                found.append(UUID(name.removeprefix(EXTERNAL_PREFIX)))
            except ValueError:
                continue
    return tuple(found)


def _draft(order: ShopOrder, items: tuple[ShopOrderItem, ...]) -> SaleDraft:
    return SaleDraft(
        external_id=f"{EXTERNAL_PREFIX}{order.id}",
        channel=SaleChannel.TELEGRAM,
        status=SALE_STATUS.get(order.status, SaleStatus.PENDING),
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
