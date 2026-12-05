"""Requests a buyer submitted; the manager confirms them outside the marketplace."""

import base64
import binascii
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from http import HTTPStatus
from typing import Any
from uuid import UUID

import sqlalchemy as sa
import structlog
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.orders.contracts.intake import (
    ORDER_INTAKE,
    OpenIncomingLine,
    OpenIncomingOrder,
    OrderIntake,
)
from gorbusha.features.shop_bot.application.customers import CustomerFacts
from gorbusha.features.shop_bot.contracts.events import (
    ShopOrderCreated,
    ShopOrderStatusChanged,
)
from gorbusha.features.shop_bot.domain.shop import (
    PLATFORM_STATUS,
    OrderStatus,
    may_cancel,
    next_status,
)
from gorbusha.features.shop_bot.infrastructure.records import (
    ShopCart,
    ShopCartItem,
    ShopOrder,
    ShopOrderItem,
)

MAX_LIMIT = 100
log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class OrderLineFacts:
    sku: str
    name: str
    price: Decimal
    quantity: int

    @property
    def total(self) -> Decimal:
        return self.price * self.quantity


@dataclass(frozen=True, slots=True)
class OrderFacts:
    id: UUID
    number: str
    status: str
    customer_name: str
    phone: str
    telegram_user_id: int
    address: str
    comment: str
    total: Decimal
    currency: str
    created_at: datetime
    items: tuple[OrderLineFacts, ...]


@dataclass(frozen=True, slots=True)
class OrderPage:
    items: tuple[OrderFacts, ...]
    next_cursor: str | None


@dataclass(frozen=True, slots=True)
class Checkout:
    """What the buyer typed before the request is created."""

    name: str
    phone: str
    address: str
    comment: str = ""


class ShopOrders:
    """Creates a request from the open cart and moves it through the manager's statuses."""

    def __init__(
        self,
        transactions: HomeTransactions,
        outbox: EventOutbox | None = None,
        *,
        ports: PortDirectory | None = None,
        intake: OrderIntake | None = None,
    ) -> None:
        self._transactions = transactions
        self._outbox = outbox
        self._ports = ports
        self._intake = intake

    async def place(
        self,
        home: Home,
        account_id: UUID,
        customer: CustomerFacts,
        checkout: Checkout,
        *,
        shop_name: str = "Магазин",
    ) -> OrderFacts:
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(home, org_id=account_id)) as session:
            order, items = await _write_order(session, account_id, customer, checkout, now)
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
            facts = await _facts(session, order)
        await self._mirror(home, account_id, order, items, shop_name)
        return facts

    async def _mirror(
        self,
        home: Home,
        account_id: UUID,
        order: ShopOrder,
        items: list[ShopCartItem],
        shop_name: str,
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
                home, account_id, _incoming(order, items, shop_name)
            )
            async with self._transactions.begin(TenancyScope(home, org_id=account_id)) as session:
                row = await session.get(ShopOrder, order.id)
                if row is not None:
                    row.platform_order_id = platform_order_id
                    row.updated_at = datetime.now(UTC)
        except Exception as error:  # noqa: BLE001 — the buyer's order stands even if the mirror fails
            log.warning("Заявка не попала в Продажи -> API", error=str(error)[:200])

    async def list(
        self,
        home: Home,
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
        after = _cursor(cursor)
        if after is not None:
            at, order_id = after
            conditions.append(
                sa.or_(
                    ShopOrder.created_at < at,
                    sa.and_(ShopOrder.created_at == at, ShopOrder.id < order_id),
                )
            )
        async with self._transactions.begin(
            TenancyScope(home, org_id=account_id), read_only=True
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
            grouped = await _items_by_order(session, [row.id for row in rows])
            facts = tuple([_order(row, grouped.get(row.id, [])) for row in rows])
        return OrderPage(facts, _encode(rows[-1]) if extra and rows else None)

    async def get(self, home: Home, account_id: UUID, order_id: UUID) -> OrderFacts:
        async with self._transactions.begin(
            TenancyScope(home, org_id=account_id), read_only=True
        ) as session:
            row = await session.get(ShopOrder, order_id)
            if row is None or row.account_id != account_id:
                raise AppError("shop_order_not_found", HTTPStatus.NOT_FOUND)
            return await _facts(session, row)

    async def for_customer(
        self, home: Home, account_id: UUID, customer_id: UUID, limit: int = 5
    ) -> tuple[OrderFacts, ...]:
        async with self._transactions.begin(
            TenancyScope(home, org_id=account_id), read_only=True
        ) as session:
            rows = list(
                await session.scalars(
                    select(ShopOrder)
                    .where(
                        ShopOrder.account_id == account_id,
                        ShopOrder.customer_id == customer_id,
                    )
                    .order_by(ShopOrder.created_at.desc())
                    .limit(limit)
                )
            )
            return tuple([await _facts(session, row) for row in rows])

    async def change_status(
        self, home: Home, account_id: UUID, order_id: UUID, target: str
    ) -> OrderFacts:
        if target not in {item.value for item in OrderStatus}:
            raise AppError("shop_order_status_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        async with self._transactions.begin(TenancyScope(home, org_id=account_id)) as session:
            row = await session.get(ShopOrder, order_id, with_for_update=True)
            if row is None or row.account_id != account_id:
                raise AppError("shop_order_not_found", HTTPStatus.NOT_FOUND)
            if row.status == target:
                return await _facts(session, row)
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
            return await _facts(session, row)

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
        return await _facts(session, row)


async def _number(session: AsyncSession) -> str:
    value = await session.scalar(text("SELECT nextval('shop_order_number_seq')"))
    return f"БТ-{int(value):05d}"


async def _facts(session: AsyncSession, order: ShopOrder) -> OrderFacts:
    items = list(
        await session.scalars(
            select(ShopOrderItem)
            .where(ShopOrderItem.order_id == order.id)
            .order_by(ShopOrderItem.created_at, ShopOrderItem.id)
        )
    )
    return _order(order, items)


async def _items_by_order(
    session: AsyncSession, order_ids: list[UUID]
) -> dict[UUID, list[ShopOrderItem]]:
    if not order_ids:
        return {}
    rows = list(
        await session.scalars(
            select(ShopOrderItem)
            .where(ShopOrderItem.order_id.in_(order_ids))
            .order_by(ShopOrderItem.created_at, ShopOrderItem.id)
        )
    )
    grouped: dict[UUID, list[ShopOrderItem]] = {}
    for row in rows:
        grouped.setdefault(row.order_id, []).append(row)
    return grouped


def _order(order: ShopOrder, items: list[ShopOrderItem]) -> OrderFacts:
    return OrderFacts(
        id=order.id,
        number=order.number,
        status=order.status,
        customer_name=order.customer_name,
        phone=order.phone,
        telegram_user_id=order.telegram_user_id,
        address=order.address,
        comment=order.comment,
        total=Decimal(order.total),
        currency=order.currency,
        created_at=order.created_at,
        items=tuple(
            OrderLineFacts(item.sku, item.name, Decimal(item.price), item.quantity)
            for item in items
        ),
    )


async def _write_order(
    session: AsyncSession,
    account_id: UUID,
    customer: CustomerFacts,
    checkout: Checkout,
    now: datetime,
) -> tuple[ShopOrder, list[ShopCartItem]]:
    """Take the open cart, turn it into an order and mark the cart ordered."""
    cart = await session.scalar(
        select(ShopCart)
        .where(
            ShopCart.account_id == account_id,
            ShopCart.customer_id == customer.id,
            ShopCart.status == "open",
        )
        .with_for_update()
    )
    if cart is None:
        raise AppError("shop_cart_empty", HTTPStatus.CONFLICT)
    items = list(await session.scalars(select(ShopCartItem).where(ShopCartItem.cart_id == cart.id)))
    if not items:
        raise AppError("shop_cart_empty", HTTPStatus.CONFLICT)
    order = ShopOrder(
        id=new_id(),
        account_id=account_id,
        number=await _number(session),
        customer_id=customer.id,
        status=OrderStatus.NEW.value,
        customer_name=checkout.name[:120],
        phone=checkout.phone[:32],
        telegram_user_id=customer.telegram_user_id,
        address=checkout.address[:500],
        comment=checkout.comment[:1000],
        total=sum((item.price * item.quantity for item in items), Decimal("0")),
        currency="RUB",
        created_at=now,
        updated_at=now,
    )
    session.add(order)
    await session.flush()
    for item in items:
        session.add(
            ShopOrderItem(
                id=new_id(),
                order_id=order.id,
                account_id=account_id,
                sku=item.sku,
                name=item.name,
                price=item.price,
                quantity=item.quantity,
                currency=item.currency,
                created_at=now,
            )
        )
    cart.status = "ordered"
    cart.updated_at = now
    await session.flush()
    return order, items


def _incoming(
    order: ShopOrder,
    items: list[ShopCartItem],
    shop_name: str,
) -> OpenIncomingOrder:
    return OpenIncomingOrder(
        customer_name=order.customer_name,
        phone=order.phone,
        address=order.address,
        comment=order.comment,
        total=Decimal(order.total),
        currency=order.currency,
        supplier_name=shop_name,
        created_at=order.created_at,
        lines=tuple(
            OpenIncomingLine(
                product_id=_uuid_or_new(item.ref),
                name=item.name,
                sku=item.sku or "",
                price=Decimal(item.price),
                quantity=item.quantity,
                currency=item.currency,
            )
            for item in items
        ),
    )


def _uuid_or_new(value: str) -> UUID:
    try:
        return UUID(value)
    except ValueError:
        return new_id()


def _encode(order: ShopOrder) -> str:
    raw = f"{order.created_at.isoformat()}|{order.id}"
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def _cursor(value: str | None) -> tuple[datetime, UUID] | None:
    if not value:
        return None
    try:
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)).decode()
        at, order_id = raw.split("|", 1)
        return datetime.fromisoformat(at), UUID(order_id)
    except (ValueError, UnicodeDecodeError, binascii.Error) as error:
        raise AppError("shop_order_cursor_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error
