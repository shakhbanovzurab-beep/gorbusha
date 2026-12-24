"""The store's sales list and money totals (G3.2)."""

import base64
import binascii
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from http import HTTPStatus
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, and_, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.search import search_condition, term_condition
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.sales.infrastructure.records import Sale, SaleItem

MAX_LIMIT = 200


@dataclass(frozen=True, slots=True)
class SaleItemFacts:
    id: UUID
    sku: str
    name: str
    quantity: int
    price: Decimal
    cost: Decimal


@dataclass(frozen=True, slots=True)
class SaleFacts:
    id: UUID
    number: str
    external_id: str | None
    channel: str
    status: str
    status_reason: str | None
    customer: str
    customer_phone: str | None
    customer_username: str | None
    customer_address: str | None
    bot_username: str | None
    manager: str | None
    total: Decimal
    cost: Decimal
    margin: Decimal
    occurred_at: datetime
    items: tuple[SaleItemFacts, ...]


@dataclass(frozen=True, slots=True)
class SaleTotals:
    paid_count: int
    revenue: Decimal
    average: Decimal
    margin: Decimal
    pending_count: int
    refunded_count: int
    telegram_count: int
    telegram_revenue: Decimal
    telegram_share: float


@dataclass(frozen=True, slots=True)
class SalesQuery:
    """The filters of one store's sales page."""

    period: int = 30
    channel: str | None = None
    query: str | None = None
    limit: int = 100
    cursor: str | None = None
    status: str | None = None


@dataclass(frozen=True, slots=True)
class SalePageFacts:
    items: tuple[SaleFacts, ...]
    next_cursor: str | None
    totals: SaleTotals


class SalesReads:
    """Reads one store's sales with a period, channel and search."""

    def __init__(self, transactions: Transactions) -> None:
        self._transactions = transactions

    async def page(self, org_id: UUID, query: SalesQuery) -> SalePageFacts:
        """One keyset page and the totals of the same filters."""
        conditions = _conditions(org_id, query.period, query.channel, query.query, query.status)
        after = _cursor(query.cursor)
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            statement = select(Sale).where(*conditions)
            if after is not None:
                at, sale_id = after
                statement = statement.where(
                    or_(Sale.occurred_at < at, and_(Sale.occurred_at == at, Sale.id < sale_id))
                )
            rows = list(
                await session.scalars(
                    statement.order_by(Sale.occurred_at.desc(), Sale.id.desc()).limit(
                        min(query.limit, MAX_LIMIT) + 1
                    )
                )
            )
            next_cursor = None
            if len(rows) > min(query.limit, MAX_LIMIT):
                rows = rows[: min(query.limit, MAX_LIMIT)]
                last = rows[-1]
                next_cursor = _encode(last.occurred_at, last.id)
            items = await _items(session, [row.id for row in rows])
            totals = await _totals(session, conditions)
        facts = tuple(_sale(row, items.get(row.id, ())) for row in rows)
        return SalePageFacts(facts, next_cursor, totals)

    async def selection(
        self,
        org_id: UUID,
        *,
        sale_ids: tuple[UUID, ...] | None = None,
        status: str | None = None,
        all_sales: bool = False,
        limit: int = 501,
    ) -> tuple[SaleFacts, ...]:
        """Sales matching a frozen Leo selection, oldest first, for planning one write."""
        conditions: list[Any] = [Sale.org_id == org_id]
        if sale_ids is not None:
            conditions.append(Sale.id.in_(list(sale_ids)))
        elif status is not None:
            conditions.append(Sale.status == status)
        elif not all_sales:
            return ()
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            rows = list(
                await session.scalars(
                    select(Sale).where(*conditions).order_by(Sale.occurred_at, Sale.id).limit(limit)
                )
            )
            items = await _items(session, [row.id for row in rows])
        return tuple(_sale(row, items.get(row.id, ())) for row in rows)


def _conditions(
    org_id: UUID,
    period: int,
    channel: str | None,
    query: str | None,
    status: str | None = None,
) -> list[Any]:
    conditions: list[Any] = [Sale.org_id == org_id]
    if period > 0:
        conditions.append(Sale.occurred_at >= datetime.now(UTC) - timedelta(days=period))
    if channel is not None:
        conditions.append(Sale.channel == channel)
    if status is not None:
        conditions.append(Sale.status == status)
    term = (query or "").strip()
    if term:

        def match_term(word: str) -> ColumnElement[bool]:
            items = exists().where(
                SaleItem.sale_id == Sale.id,
                SaleItem.org_id == org_id,
                or_(
                    term_condition(SaleItem.name, word),
                    term_condition(SaleItem.sku, word),
                ),
            )
            return or_(
                term_condition(Sale.number, word),
                term_condition(Sale.customer, word),
                term_condition(Sale.customer_phone, word),
                term_condition(Sale.customer_username, word),
                term_condition(Sale.customer_address, word),
                items,
            )

        conditions.append(search_condition(term, match_term))
    return conditions


async def _items(
    session: AsyncSession, sale_ids: list[UUID]
) -> dict[UUID, tuple[SaleItemFacts, ...]]:
    if not sale_ids:
        return {}
    rows = list(
        await session.scalars(
            select(SaleItem)
            .where(SaleItem.sale_id.in_(sale_ids))
            .order_by(SaleItem.created_at, SaleItem.id)
        )
    )
    grouped: dict[UUID, list[SaleItemFacts]] = {}
    for row in rows:
        grouped.setdefault(row.sale_id, []).append(
            SaleItemFacts(row.id, row.sku, row.name, row.quantity, row.price, row.cost)
        )
    return {key: tuple(value) for key, value in grouped.items()}


async def _totals(session: AsyncSession, conditions: list[Any]) -> SaleTotals:
    paid = Sale.status == "paid"
    telegram = and_(paid, Sale.channel == "telegram")
    row = (
        await session.execute(
            select(
                func.count().filter(paid),
                func.coalesce(func.sum(Sale.total).filter(paid), 0),
                func.coalesce(func.sum(Sale.margin).filter(paid), 0),
                func.count().filter(Sale.status == "pending"),
                func.count().filter(Sale.status == "refunded"),
                func.count().filter(telegram),
                func.coalesce(func.sum(Sale.total).filter(telegram), 0),
            ).where(*conditions)
        )
    ).one()
    paid_count, revenue, margin = int(row[0]), Decimal(row[1]), Decimal(row[2])
    return SaleTotals(
        paid_count=paid_count,
        revenue=revenue,
        average=revenue / paid_count if paid_count else Decimal("0"),
        margin=margin,
        pending_count=int(row[3]),
        refunded_count=int(row[4]),
        telegram_count=int(row[5]),
        telegram_revenue=Decimal(row[6]),
        telegram_share=float(Decimal(row[6]) / revenue) if revenue else 0.0,
    )


async def sale_facts(session: AsyncSession, sale: Sale) -> SaleFacts:
    """One sale with its lines."""
    items = await _items(session, [sale.id])
    return _sale(sale, items.get(sale.id, ()))


def _sale(row: Sale, items: tuple[SaleItemFacts, ...]) -> SaleFacts:
    return SaleFacts(
        id=row.id,
        number=row.number,
        external_id=row.external_id,
        channel=row.channel,
        status=row.status,
        status_reason=row.status_reason,
        customer=row.customer,
        customer_phone=row.customer_phone,
        customer_username=row.customer_username,
        customer_address=row.customer_address,
        bot_username=row.bot_username,
        manager=row.manager,
        total=row.total,
        cost=row.cost,
        margin=row.margin,
        occurred_at=row.occurred_at,
        items=items,
    )


def _encode(at: datetime, sale_id: UUID) -> str:
    return base64.urlsafe_b64encode(f"{at.isoformat()}|{sale_id}".encode()).decode().rstrip("=")


def _cursor(cursor: str | None) -> tuple[datetime, UUID] | None:
    if not cursor:
        return None
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        at, sale_id = raw.split("|", 1)
        return datetime.fromisoformat(at), UUID(sale_id)
    except (ValueError, UnicodeDecodeError, binascii.Error) as error:
        raise AppError("sale_cursor_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error
