"""Keeping the sales that await payment at the store's current prices."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.sales.contracts.events import SaleRecorded
from gorbusha.features.sales.contracts.origin import SALE_ORIGINS
from gorbusha.features.sales.contracts.prices import ProductPriceChange, price_key
from gorbusha.features.sales.domain.sales import SaleStatus
from gorbusha.features.sales.infrastructure.records import Sale, SaleItem

log = structlog.stdlib.get_logger(__name__)


class PendingSalePrices:
    """Reprices existing pending sales of every channel; it never creates or revives a sale."""

    def __init__(self, outbox: EventOutbox, ports: PortDirectory) -> None:
        self._outbox = outbox
        self._ports = ports

    async def product_prices_changed(
        self, session: AsyncSession, org_id: UUID, changes: tuple[ProductPriceChange, ...]
    ) -> None:
        """Apply the prices by SKU to pending sales; paid and refunded ones stay as they are.

        A line whose SKU has no price now keeps the price it was sold at. The sale's
        idempotency key and request hash stay: a retry of its request is still the same sale.
        """
        prices = {price_key(change.sku): change for change in changes}
        prices.pop("", None)
        if not prices:
            return
        # Статус перечитывается под блокировкой строки: оплаченная в эту секунду сюда не попадёт.
        sales = {
            sale.id: sale
            for sale in await session.scalars(
                select(Sale)
                .where(Sale.org_id == org_id, Sale.status == SaleStatus.PENDING.value)
                .order_by(Sale.id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        }
        if not sales:
            return
        lines: dict[UUID, list[SaleItem]] = {}
        for line in await session.scalars(select(SaleItem).where(SaleItem.sale_id.in_(sales))):
            lines.setdefault(line.sale_id, []).append(line)
        changed = [
            sale
            for sale_id, sale in sales.items()
            if _reprice(lines.get(sale_id, []), prices) and _total(sale, lines[sale_id])
        ]
        if not changed:
            return
        await self._publish(session, org_id, changed)
        names = tuple(sale.external_id for sale in changed if sale.external_id)
        for origin in self._ports.all(SALE_ORIGINS):
            await origin.sales_repriced(session, org_id, names, changes)
        log.info("Продажи, ожидающие оплаты, пересчитаны", sales=len(changed), pending=len(sales))

    async def _publish(self, session: AsyncSession, org_id: UUID, sales: list[Sale]) -> None:
        for sale in sales:
            await self._outbox.add(
                session,
                SaleRecorded(
                    sale_id=sale.id,
                    store_org_id=org_id,
                    channel=sale.channel,
                    status=sale.status,
                    total=sale.total,
                    occurred_at=sale.occurred_at,
                ),
            )
        await session.flush()


def _reprice(lines: list[SaleItem], prices: dict[str, ProductPriceChange]) -> bool:
    """Whether any line of the sale took a new price or cost."""
    changed = False
    for line in lines:
        price = prices.get(price_key(line.sku))
        if price is None:
            continue
        cost = line.cost if price.purchase_price is None else price.purchase_price
        if (line.price, line.cost) != (price.retail_price, cost):
            line.price, line.cost = price.retail_price, cost
            changed = True
    return changed


def _total(sale: Sale, lines: list[SaleItem]) -> bool:
    sale.total = sum((line.price * line.quantity for line in lines), Decimal(0))
    sale.cost = sum((line.cost * line.quantity for line in lines), Decimal(0))
    sale.margin = sale.total - sale.cost
    sale.updated_at = datetime.now(UTC)
    return True
