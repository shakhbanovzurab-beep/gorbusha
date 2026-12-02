"""The open API's order projections (G5.2)."""

import base64
import binascii
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from http import HTTPStatus
from typing import Any
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy import Row, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.pagination.cursor import InvalidCursorError
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.orders.application.drafts import AddLine, DraftFacts, DraftPatch, Drafts
from gorbusha.features.orders.application.facts import OrderFacts
from gorbusha.features.orders.application.orders import ActorContext, OrdersView
from gorbusha.features.orders.application.send import DraftSender, OrderOrigin
from gorbusha.features.orders.contracts.open import (
    OpenOrder,
    OpenOrderChange,
    OpenOrderDraft,
    OpenOrderFilter,
    OpenOrderPage,
    OpenStore,
)
from gorbusha.features.orders.domain.orders import OrderSource
from gorbusha.features.orders.infrastructure.records import Order, OrderItem
from gorbusha.features.workspaces.contracts import AccountKind

MAX_LIMIT = 200


class OpenOrderService:
    """Reads one side's orders and the supplier's client stores."""

    def __init__(
        self,
        transactions: HomeTransactions,
        ports: PortDirectory | None = None,
        outbox: EventOutbox | None = None,
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._outbox = outbox

    async def list(
        self,
        home: Home,
        org_id: UUID,
        kind: str,
        filters: OpenOrderFilter,
    ) -> OpenOrderPage:
        size = max(1, min(filters.limit, MAX_LIMIT))
        side = Order.org_id == org_id if kind == "store" else Order.supplier_org_id == org_id
        conditions: list[Any] = [side]
        if filters.status:
            conditions.append(Order.status == filters.status)
        if filters.since is not None:
            conditions.append(Order.created_at >= filters.since)
        after = _cursor(filters.cursor)
        if after is not None:
            at, order_id = after
            conditions.append(
                sa.or_(
                    Order.created_at < at,
                    sa.and_(Order.created_at == at, Order.id < order_id),
                )
            )
        total = func.coalesce(func.sum(OrderItem.price * OrderItem.quantity), 0).label("total")
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            rows = (
                await session.execute(
                    select(Order, total)
                    .outerjoin(OrderItem, OrderItem.order_id == Order.id)
                    .where(*conditions)
                    .group_by(Order.id)
                    .order_by(Order.created_at.desc(), Order.id.desc())
                    .limit(size + 1)
                )
            ).all()
        extra = len(rows) > size
        rows = rows[:size]
        items = tuple(_order(row.Order, Decimal(row.total)) for row in rows)
        return OpenOrderPage(items, _encode_order(rows[-1].Order) if extra and rows else None)

    async def get(
        self,
        session: AsyncSession,
        org_id: UUID,
        kind: str,
        order_id: UUID,
    ) -> OpenOrder | None:
        side = Order.org_id == org_id if kind == "store" else Order.supplier_org_id == org_id
        total = func.coalesce(func.sum(OrderItem.price * OrderItem.quantity), 0).label("total")
        row = (
            await session.execute(
                select(Order, total)
                .outerjoin(OrderItem, OrderItem.order_id == Order.id)
                .where(Order.id == order_id, side)
                .group_by(Order.id)
            )
        ).one_or_none()
        return None if row is None else _order(row.Order, Decimal(row.total))

    async def stores(
        self, home: Home, supplier_id: UUID, *, limit: int = 50, cursor: str | None = None
    ) -> tuple[tuple[OpenStore, ...], str | None]:
        size = max(1, min(limit, MAX_LIMIT))
        border = datetime.now(UTC) - timedelta(days=30)
        total = func.coalesce(func.sum(OrderItem.price * OrderItem.quantity), 0).label("total")
        grouped = (
            select(
                Order.org_id.label("store_id"),
                Order.store_name,
                Order.store_city,
                func.count(func.distinct(Order.id)).label("orders"),
                total,
            )
            .join(OrderItem, OrderItem.order_id == Order.id)
            .where(Order.supplier_org_id == supplier_id, Order.created_at >= border)
            .group_by(Order.org_id, Order.store_name, Order.store_city)
            .subquery("stores")
        )
        conditions: list[Any] = []
        after = _cursor(cursor)
        if after is not None:
            name, store_id = after
            conditions.append(
                sa.or_(
                    grouped.c.store_name > name,
                    sa.and_(grouped.c.store_name == name, grouped.c.store_id > store_id),
                )
            )
        async with self._transactions.begin(
            TenancyScope(home, org_id=supplier_id), read_only=True
        ) as session:
            rows = (
                await session.execute(
                    select(grouped)
                    .where(*conditions)
                    .order_by(grouped.c.store_name, grouped.c.store_id)
                    .limit(size + 1)
                )
            ).all()
        extra = len(rows) > size
        rows = rows[:size]
        items = tuple(
            OpenStore(
                row.store_id,
                row.store_name,
                row.store_city,
                int(row.orders),
                Decimal(row.total),
            )
            for row in rows
        )
        return items, _encode_store(rows[-1]) if extra and rows else None

    async def transition(
        self,
        home: Home,
        org_id: UUID,
        kind: str,
        user_id: UUID,
        change: OpenOrderChange,
    ) -> OpenOrder:
        if self._ports is None or self._outbox is None:
            raise NotImplementedError
        actor = ActorContext(home, org_id, user_id, AccountKind(kind))
        facts = await OrdersView(self._transactions, self._ports, self._outbox).transition(
            actor, change.order_id, change.status
        )
        return _facts(facts)

    async def create(self, home: Home, org_id: UUID, draft: OpenOrderDraft) -> OpenOrder:
        if self._ports is None or self._outbox is None:
            raise NotImplementedError
        if draft.idempotency_key is not None:
            existing = await self.by_idempotency_key(
                home, org_id, draft.idempotency_key, draft.request_hash
            )
            if existing is not None:
                return existing
        drafts = Drafts(self._transactions, self._ports)
        if await drafts.list(home, org_id):
            raise AppError("draft_in_progress", HTTPStatus.CONFLICT)
        created = await self._new_draft(drafts, home, org_id, draft.user_id)
        try:
            return await self._send(drafts, home, org_id, draft, created)
        except IntegrityError:
            existing = await self._replayed(drafts, home, org_id, draft, created)
            if existing is not None:
                return existing
            raise
        except Exception:
            with suppress(Exception):
                await drafts.discard_open(home, org_id, created.id)
            raise

    async def _new_draft(
        self, drafts: Drafts, home: Home, org_id: UUID, user_id: UUID
    ) -> DraftFacts:
        try:
            return await drafts.create(home, org_id, user_id)
        except IntegrityError as error:
            raise AppError("draft_in_progress", HTTPStatus.CONFLICT) from error

    async def _send(
        self,
        drafts: Drafts,
        home: Home,
        org_id: UUID,
        draft: OpenOrderDraft,
        created: DraftFacts,
    ) -> OpenOrder:
        if self._ports is None or self._outbox is None:
            raise NotImplementedError
        if draft.comment or draft.delivery:
            await drafts.patch(
                home,
                org_id,
                created.id,
                DraftPatch(delivery=draft.delivery, comment=draft.comment),
            )
        added = await drafts.add_items(
            home,
            org_id,
            created.id,
            [AddLine(draft.supplier_id, line.product_id, line.quantity) for line in draft.lines],
        )
        orders = await DraftSender(self._transactions, self._ports, self._outbox).send(
            home,
            org_id,
            draft.user_id,
            added.id,
            OrderOrigin(OrderSource.API, draft.idempotency_key, draft.request_hash),
        )
        if not orders:
            raise AppError("order_not_created", HTTPStatus.CONFLICT)
        return _facts(orders[0])

    async def _replayed(
        self,
        drafts: Drafts,
        home: Home,
        org_id: UUID,
        draft: OpenOrderDraft,
        created: DraftFacts,
    ) -> OpenOrder | None:
        if draft.idempotency_key is None:
            return None
        existing = await self.by_idempotency_key(
            home, org_id, draft.idempotency_key, draft.request_hash
        )
        if existing is not None:
            with suppress(Exception):
                await drafts.discard_open(home, org_id, created.id)
        return existing

    async def by_idempotency_key(
        self,
        home: Home,
        org_id: UUID,
        key: str,
        request_hash: str | None = None,
    ) -> OpenOrder | None:
        """The order a previous attempt with this key created, if any."""
        total = func.coalesce(func.sum(OrderItem.price * OrderItem.quantity), 0).label("total")
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            row = (
                await session.execute(
                    select(Order, total)
                    .outerjoin(OrderItem, OrderItem.order_id == Order.id)
                    .where(
                        Order.org_id == org_id,
                        Order.api_idempotency_key == key,
                    )
                    .group_by(Order.id)
                )
            ).one_or_none()
        if row is None:
            return None
        if request_hash is not None and row.Order.api_idempotency_hash != request_hash:
            raise AppError("idempotency_key_reused", HTTPStatus.UNPROCESSABLE_ENTITY)
        return _order(row.Order, Decimal(row.total))


def _facts(facts: OrderFacts) -> OpenOrder:
    return OpenOrder(
        facts.id,
        facts.number,
        facts.store_id,
        facts.supplier_id,
        facts.status,
        facts.total,
        "RUB",
        facts.created_at,
        facts.updated_at,
    )


def _order(row: Order, total: Decimal) -> OpenOrder:
    return OpenOrder(
        row.id,
        row.number,
        row.org_id,
        row.supplier_org_id,
        row.status,
        total,
        "RUB",
        row.created_at,
        row.updated_at,
    )


def _encode_order(row: Order) -> str:
    raw = f"{row.created_at.isoformat()}|{row.id}"
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def _encode_store(row: Row[tuple[object, ...]]) -> str:
    raw = f"{row.store_name}|{row.store_id}"
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def _cursor(value: str | None) -> tuple[Any, ...] | None:
    if not value:
        return None
    try:
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)).decode()
        left, right = raw.split("|", 1)
        try:
            return datetime.fromisoformat(left), UUID(right)
        except ValueError:
            return left, UUID(right)
    except (ValueError, UnicodeDecodeError, binascii.Error) as error:
        raise InvalidCursorError from error
