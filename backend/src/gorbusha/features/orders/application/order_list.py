"""One side's orders: a page of the list, the counts by status and the summary (G2.4).

The history only grows, so nothing here reads all of it into the process: the list is a
page after a cursor, and the numbers beside it are counted by PostgreSQL.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Final
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import ColumnElement, and_, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.search import search_condition, term_condition
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.pagination.cursor import CursorCodec
from gorbusha.core.pagination.page import Page, PageRequest, page_of
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.orders.application.context import ActorContext
from gorbusha.features.orders.application.facts import OrderFacts, live_orders, order_facts_many
from gorbusha.features.orders.domain.orders import OrderStatus
from gorbusha.features.orders.infrastructure.records import Order, OrderItem
from gorbusha.features.workspaces.contracts import AccountKind
from gorbusha.features.workspaces.contracts.batches import PUBLIC_ACCOUNTS

ORDERS_PAGE: Final = 100
ORDERS_MAX_PAGE: Final = 200


class OrderPosition(BaseModel):
    """Where a page of orders ended."""

    created_at: datetime
    id: UUID


CODEC: Final = CursorCodec("orders.list", OrderPosition)


@dataclass(frozen=True, slots=True)
class OrderFilter:
    """What narrows the list: any of the statuses, the other side, a text."""

    statuses: tuple[OrderStatus, ...] = ()
    counterparty: UUID | None = None
    text: str | None = None


@dataclass(frozen=True, slots=True)
class Counterparty:
    """The other side of at least one order, and how many orders there are with it."""

    id: UUID
    name: str
    orders: int


@dataclass(frozen=True, slots=True)
class OrderSummary:
    """The whole history in numbers: by status, by the other side, and the sum."""

    statuses: Mapping[OrderStatus, int]
    amount: Decimal
    counterparties: tuple[Counterparty, ...]


class OrderLists:
    """Reads the orders one side still sees."""

    def __init__(self, transactions: Transactions, ports: PortDirectory) -> None:
        self._transactions = transactions
        self._ports = ports

    async def page(
        self, actor: ActorContext, filters: OrderFilter, request: PageRequest
    ) -> Page[OrderFacts]:
        """The orders after the cursor, newest first."""
        conditions = [*side_of(actor), *_filters(actor, filters)]
        if request.cursor is not None:
            conditions.append(_after(CODEC.decode(request.cursor)))
        async with self._transactions.begin(
            TenancyScope(org_id=actor.org_id), read_only=True
        ) as session:
            rows = list(
                await session.scalars(
                    select(Order)
                    .where(*conditions)
                    .order_by(Order.created_at.desc(), Order.id)
                    .limit(request.limit + 1)
                )
            )
            page = page_of(rows, request, CODEC, lambda row: row, _position)
            facts = await order_facts_many(session, page.items)
            found = await live_orders(session, facts, self._ports)
        return Page(items=list(found), next_cursor=page.next_cursor)

    async def counts(self, actor: ActorContext) -> Mapping[OrderStatus, int]:
        """How many orders stand in each status; a status without orders is zero."""
        async with self._transactions.begin(
            TenancyScope(org_id=actor.org_id), read_only=True
        ) as session:
            rows = await session.execute(
                select(Order.status, func.count()).where(*side_of(actor)).group_by(Order.status)
            )
            return _by_status({status: count for status, count in rows})

    async def summary(self, actor: ActorContext) -> OrderSummary:
        """Every status and counterparty counted, and the sum without cancelled orders."""
        async with self._transactions.begin(
            TenancyScope(org_id=actor.org_id), read_only=True
        ) as session:
            other = _other_side(actor)
            rows = (
                await session.execute(
                    select(other, Order.status, func.count(), func.max(_other_name(actor)))
                    .where(*side_of(actor))
                    .group_by(other, Order.status)
                )
            ).all()
            amount = await session.scalar(
                select(func.coalesce(func.sum(OrderItem.price * OrderItem.quantity), 0))
                .select_from(Order)
                .join(OrderItem, OrderItem.order_id == Order.id)
                .where(*side_of(actor), Order.status != OrderStatus.CANCELLED)
            )
            statuses: dict[str, int] = {}
            orders: dict[UUID, int] = {}
            names: dict[UUID, str] = {}
            for counterparty, status, count, name in rows:
                statuses[status] = statuses.get(status, 0) + count
                orders[counterparty] = orders.get(counterparty, 0) + count
                names[counterparty] = name
            names |= await self._current_names(session, set(orders))
        return OrderSummary(
            statuses=_by_status(statuses),
            amount=Decimal(amount or 0),
            counterparties=tuple(
                sorted(
                    (Counterparty(key, names[key], count) for key, count in orders.items()),
                    key=lambda item: (item.name.casefold(), item.id),
                )
            ),
        )

    async def _current_names(self, session: AsyncSession, ids: set[UUID]) -> dict[UUID, str]:
        """The accounts' names today; an erased account keeps the name its orders remember."""
        if not ids:
            return {}
        accounts = await self._ports.get(PUBLIC_ACCOUNTS).public_accounts(session, ids)
        return {key: account.name for key, account in accounts.items()}


def side_of(actor: ActorContext) -> tuple[ColumnElement[bool], ColumnElement[bool]]:
    """The actor's own orders that this side has not removed from its list."""
    if actor.kind is AccountKind.STORE:
        return Order.org_id == actor.org_id, Order.store_deleted_at.is_(None)
    return Order.supplier_org_id == actor.org_id, Order.supplier_deleted_at.is_(None)


def _other_side(actor: ActorContext) -> ColumnElement[UUID]:
    column = Order.supplier_org_id if actor.kind is AccountKind.STORE else Order.org_id
    return column.expression


def _other_name(actor: ActorContext) -> ColumnElement[str]:
    column = Order.supplier_name if actor.kind is AccountKind.STORE else Order.store_name
    return column.expression


def _filters(actor: ActorContext, filters: OrderFilter) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = []
    if filters.statuses:
        conditions.append(Order.status.in_([status.value for status in filters.statuses]))
    if filters.counterparty is not None:
        conditions.append(_other_side(actor) == filters.counterparty)
    if filters.text:
        conditions.append(search_condition(filters.text, _matches))
    return conditions


def _matches(term: str) -> ColumnElement[bool]:
    """One word of the search: the number, either side's details, the comment or a line."""
    line = exists(
        select(OrderItem.id).where(
            OrderItem.order_id == Order.id,
            or_(term_condition(OrderItem.name, term), term_condition(OrderItem.sku, term)),
        )
    )
    columns = (
        Order.number,
        Order.store_name,
        Order.supplier_name,
        Order.comment,
        Order.store_city,
        Order.store_contact,
        Order.store_phone,
        Order.store_profile,
        Order.store_address,
        Order.store_telegram,
    )
    return or_(*(term_condition(column, term) for column in columns), line)


def _after(position: OrderPosition) -> ColumnElement[bool]:
    return or_(
        Order.created_at < position.created_at,
        and_(Order.created_at == position.created_at, Order.id > position.id),
    )


def _position(order: Order) -> OrderPosition:
    return OrderPosition(created_at=order.created_at, id=order.id)


def _by_status(found: Mapping[str, int]) -> dict[OrderStatus, int]:
    return {status: found.get(status.value, 0) for status in OrderStatus}
