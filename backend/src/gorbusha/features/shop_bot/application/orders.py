"""Requests a buyer submitted; the manager confirms them outside the marketplace."""

from collections.abc import Mapping
from datetime import UTC, datetime
from decimal import Decimal
from http import HTTPStatus
from typing import Any
from uuid import UUID

import sqlalchemy as sa
import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.orders.contracts.intake import ORDER_INTAKE, OrderIntake
from gorbusha.features.shop_bot.application.catalog import ShopProduct
from gorbusha.features.shop_bot.application.customers import CustomerFacts
from gorbusha.features.shop_bot.application.order_facts import (
    Checkout,
    OrderFacts,
    OrderLineFacts,
    OrderPage,
)
from gorbusha.features.shop_bot.application.order_reads import (
    decode_cursor,
    encode_cursor,
    items_by_order,
    order_facts,
    order_of,
)
from gorbusha.features.shop_bot.application.order_write import incoming_order, write_order
from gorbusha.features.shop_bot.application.sale_sync import SaleSync
from gorbusha.features.shop_bot.contracts.events import ShopOrderCreated, ShopOrderStatusChanged
from gorbusha.features.shop_bot.domain.shop import (
    PLATFORM_STATUS,
    OrderStatus,
    may_cancel,
    next_status,
)
from gorbusha.features.shop_bot.infrastructure.records import (
    ShopCartItem,
    ShopOrder,
)

MAX_LIMIT = 100
log = structlog.stdlib.get_logger(__name__)
__all__ = ["Checkout", "OrderFacts", "OrderLineFacts", "OrderPage", "ShopOrders"]


class ShopOrders:
    """Creates a request from the open cart and moves it through the manager's statuses."""

    def __init__(
        self,
        transactions: Transactions,
        outbox: EventOutbox | None = None,
        *,
        ports: PortDirectory | None = None,
        intake: OrderIntake | None = None,
    ) -> None:
        self._transactions = transactions
        self._outbox = outbox
        self._ports = ports
        self._intake = intake
        self._sales = SaleSync(transactions, ports)

    async def place(  # noqa: PLR0913 — the buyer, checkout, shop and live product view
        self,
        account_id: UUID,
        customer: CustomerFacts,
        checkout: Checkout,
        *,
        shop_name: str = "Магазин",
        bot_username: str = "telegram_bot",
        products: Mapping[str, ShopProduct] | None = None,
    ) -> OrderFacts:
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(org_id=account_id)) as session:
            order, items = await write_order(
                session,
                account_id,
                customer,
                checkout,
                now,
                products=products,
                bot_username=bot_username,
            )
            if self._outbox is not None:
                await self._outbox.add(
                    session,
                    ShopOrderCreated(
                        org_id=account_id,
                        order_id=order.id,
                        status=order.status,
                        total=Decimal(order.total),
                    ),
                )
            facts = await order_facts(session, order)
        await self._mirror(account_id, order, items, shop_name, products)
        await self._sales.record_for(account_id, order.id)
        return facts

    async def _mirror(
        self,
        account_id: UUID,
        order: ShopOrder,
        items: list[ShopCartItem],
        shop_name: str,
        products: Mapping[str, ShopProduct] | None,
    ) -> None:
        """Mirror the request into Sales -> API; a mirror failure keeps the order."""
        intake = self._intake
        if intake is None and self._ports is not None:
            try:
                intake = self._ports.get(ORDER_INTAKE)
            except LookupError:
                intake = None
        if intake is None:
            return
        try:
            platform_order_id = await intake.record(
                account_id, incoming_order(order, items, shop_name, products)
            )
            async with self._transactions.begin(TenancyScope(org_id=account_id)) as session:
                row = await session.get(ShopOrder, order.id)
                if row is not None:
                    row.platform_order_id = platform_order_id
                    row.updated_at = datetime.now(UTC)
        except Exception as error:  # noqa: BLE001 — the buyer's order stands even if mirror fails
            log.warning("Заявка не попала в Продажи -> API", error=str(error)[:200])

    async def list(
        self,
        account_id: UUID,
        *,
        status: str | None = None,
        cursor: str | None = None,
        limit: int = 50,
    ) -> OrderPage:
        size = max(1, min(limit, MAX_LIMIT))
        conditions: list[Any] = [ShopOrder.account_id == account_id]
        if status:
            conditions.append(ShopOrder.status == status)
        after = decode_cursor(cursor)
        if after is not None:
            at, order_id = after
            conditions.append(
                sa.or_(
                    ShopOrder.created_at < at,
                    sa.and_(ShopOrder.created_at == at, ShopOrder.id < order_id),
                )
            )
        async with self._transactions.begin(
            TenancyScope(org_id=account_id), read_only=True
        ) as session:
            rows = list(
                await session.scalars(
                    select(ShopOrder)
                    .where(*conditions)
                    .order_by(ShopOrder.created_at.desc(), ShopOrder.id.desc())
                    .limit(size + 1)
                )
            )
            extra = len(rows) > size
            rows = rows[:size]
            grouped = await items_by_order(session, [row.id for row in rows])
            facts = tuple([order_of(row, grouped.get(row.id, [])) for row in rows])
        return OrderPage(facts, encode_cursor(rows[-1]) if extra and rows else None)

    async def get(self, account_id: UUID, order_id: UUID) -> OrderFacts:
        async with self._transactions.begin(
            TenancyScope(org_id=account_id), read_only=True
        ) as session:
            row = await session.get(ShopOrder, order_id)
            if row is None or row.account_id != account_id:
                raise AppError("shop_order_not_found", HTTPStatus.NOT_FOUND)
            return await order_facts(session, row)

    async def for_customer(
        self, account_id: UUID, customer_id: UUID, limit: int = 5
    ) -> tuple[OrderFacts, ...]:
        async with self._transactions.begin(
            TenancyScope(org_id=account_id), read_only=True
        ) as session:
            rows = list(
                await session.scalars(
                    select(ShopOrder)
                    .where(ShopOrder.account_id == account_id, ShopOrder.customer_id == customer_id)
                    .order_by(ShopOrder.created_at.desc())
                    .limit(limit)
                )
            )
            return tuple([await order_facts(session, row) for row in rows])

    async def change_status(self, account_id: UUID, order_id: UUID, target: str) -> OrderFacts:
        if target not in {item.value for item in OrderStatus}:
            raise AppError("shop_order_status_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        changed = False
        facts: OrderFacts
        async with self._transactions.begin(TenancyScope(org_id=account_id)) as session:
            row = await session.get(ShopOrder, order_id, with_for_update=True)
            if row is None or row.account_id != account_id:
                raise AppError("shop_order_not_found", HTTPStatus.NOT_FOUND)
            if row.status != target:
                if target == OrderStatus.CANCELLED.value:
                    if not may_cancel(row.status):
                        raise AppError("shop_order_status_invalid", HTTPStatus.CONFLICT)
                elif next_status(row.status) != target:
                    raise AppError("shop_order_status_invalid", HTTPStatus.CONFLICT)
                row.status = target
                row.updated_at = datetime.now(UTC)
                await session.flush()
                if self._outbox is not None:
                    await self._outbox.add(
                        session,
                        ShopOrderStatusChanged(org_id=account_id, order_id=row.id, status=target),
                    )
                changed = True
            facts = await order_facts(session, row)
        if changed:
            await self._sales.record_for(account_id, order_id)
        return facts

    async def sync_platform_status(
        self,
        session: AsyncSession,
        account_id: UUID,
        platform_order_id: UUID,
        target: str,
    ) -> OrderFacts | None:
        """A platform Sales -> API status change reaches its mirrored request."""
        mapped = PLATFORM_STATUS.get(target)
        if mapped is None:
            return None
        row = await session.scalar(
            select(ShopOrder)
            .where(
                ShopOrder.account_id == account_id,
                ShopOrder.platform_order_id == platform_order_id,
            )
            .with_for_update()
        )
        if row is None:
            return None
        if row.status != mapped:
            row.status = mapped
            row.updated_at = datetime.now(UTC)
            await session.flush()
        return await order_facts(session, row)
