"""The store dashboard read from the daily projection (G6.3)."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.business_calendar import BusinessCalendar
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.analytics.application.supplier import Point
from gorbusha.features.analytics.domain.windows import StorePeriod, Window, store_window
from gorbusha.features.analytics.infrastructure.records import AccountDaily
from gorbusha.features.inventory.contracts.analytics import INVENTORY_ANALYTICS
from gorbusha.features.orders.contracts.analytics import ORDERS_ANALYTICS
from gorbusha.features.workspaces.contracts.batches import PUBLIC_ACCOUNTS

ACTIVE = ("sent", "processing", "packed")


@dataclass(frozen=True, slots=True)
class Attention:
    """What needs the shop's hand today."""

    drafts: int
    shipped: int
    out_of_stock: int


@dataclass(frozen=True, slots=True)
class StoreDashboard:
    """Every number the store's dashboard shows, derived and reconciled."""

    period: StorePeriod
    points: tuple[Point, ...]
    revenue_points: tuple[Point, ...]
    profit_points: tuple[Point, ...]
    total: Decimal
    previous: Decimal
    delta: float | None
    revenue: Decimal
    revenue_delta: float | None
    profit: Decimal
    profit_delta: float | None
    sales: int
    sales_delta: float | None
    purchased_units: int
    active_products: int
    pending_positions: int
    active_orders: int
    shipped_orders: int
    draft_orders: int
    suppliers: int
    average_order: Decimal
    out_of_stock: int
    top_suppliers: tuple[dict[str, Any], ...]
    top_products: tuple[dict[str, Any], ...]
    top_brands: tuple[dict[str, Any], ...]
    categories: tuple[dict[str, Any], ...]
    recent: tuple[dict[str, Any], ...]
    attention: Attention


@dataclass(frozen=True, slots=True)
class _StoreInputs:
    """The loaded rows and side facts of one store dashboard request."""

    period: StorePeriod
    window: Window
    current: list[AccountDaily]
    previous: list[AccountDaily]
    purchased: int
    active_products: int
    suppliers: tuple[dict[str, Any], ...]


class StoreDashboardReads:
    """Reads one store's days; the route shapes the contract."""

    def __init__(
        self,
        transactions: HomeTransactions,
        business: BusinessCalendar,
        ports: PortDirectory | None = None,
    ) -> None:
        self._transactions = transactions
        self._business = business
        self._ports = ports

    async def read(
        self, home: Home, account_id: UUID, period: StorePeriod, today: date | None = None
    ) -> StoreDashboard:
        window = store_window(period, today or self._business.date_of(datetime.now(UTC)))
        rows, purchased = await self._load(home, account_id, window)
        current, previous = _windows(rows, window)
        suppliers = await self._live_suppliers(home, _merged(current, "top_suppliers", "amount"))
        active_products = await self._active_products(home, account_id)
        return _dashboard(
            _StoreInputs(period, window, current, previous, purchased, active_products, suppliers)
        )

    async def _load(
        self, home: Home, account_id: UUID, window: Window
    ) -> tuple[list[AccountDaily], int]:
        """The account's daily rows and the units bought from other accounts."""
        async with self._transactions.begin(
            TenancyScope(home, org_id=account_id), read_only=True
        ) as session:
            rows = list(
                await session.scalars(
                    select(AccountDaily)
                    .where(
                        AccountDaily.account_id == account_id,
                        AccountDaily.day >= window.previous_start,
                        AccountDaily.day <= window.end,
                    )
                    .order_by(AccountDaily.day)
                )
            )
            purchased = 0
            if self._ports is not None:
                order_rows = await self._ports.get(ORDERS_ANALYTICS).created_between(
                    session,
                    self._business.midnight(window.start),
                    self._business.midnight(window.end + timedelta(days=1)),
                )
                purchased = sum(
                    order.units
                    for order in order_rows
                    if order.store_org_id == account_id
                    and order.supplier_org_id != account_id
                    and order.status != "cancelled"
                )
        return rows, purchased

    async def _active_products(self, home: Home, account_id: UUID) -> int:
        if self._ports is None:
            return 0
        return (await self._ports.get(INVENTORY_ANALYTICS).totals(home, account_id)).products

    async def _live_suppliers(
        self, home: Home, suppliers: tuple[dict[str, Any], ...]
    ) -> tuple[dict[str, Any], ...]:
        if self._ports is None or not suppliers:
            return suppliers
        ids = {UUID(str(item["id"])) for item in suppliers if "id" in item}
        async with self._transactions.begin(TenancyScope(home), read_only=True) as session:
            live = await self._ports.get(PUBLIC_ACCOUNTS).public_accounts(session, ids)
        return tuple(
            {**item, "name": live[UUID(str(item["id"]))].name}
            if "id" in item and UUID(str(item["id"])) in live
            else item
            for item in suppliers
        )


def _dashboard(source: _StoreInputs) -> StoreDashboard:
    current = source.current
    previous = source.previous
    window = source.window
    period = source.period
    latest = current[-1] if current else None
    total = sum((row.purchases for row in current), Decimal())
    before = sum((row.purchases for row in previous), Decimal())
    revenue = sum((row.revenue for row in current), Decimal())
    before_revenue = sum((row.revenue for row in previous), Decimal())
    profit = sum((row.margin for row in current), Decimal())
    before_profit = sum((row.margin for row in previous), Decimal())
    sales = sum(row.sales for row in current)
    before_sales = sum(row.sales for row in previous)
    orders = sum(row.orders for row in current)
    statuses = _status_counts(latest)
    shipped = statuses.get("shipped", 0)
    draft = _number(latest, "draft_orders")
    out_of_stock = _number(latest, "out_of_stock")
    return StoreDashboard(
        period=period,
        points=_points(current, window.start, window.end, period, "purchases"),
        revenue_points=_points(current, window.start, window.end, period, "revenue"),
        profit_points=_points(current, window.start, window.end, period, "margin"),
        total=total,
        previous=before,
        delta=_delta(total, before),
        revenue=revenue,
        revenue_delta=_delta(revenue, before_revenue),
        profit=profit,
        profit_delta=_delta(profit, before_profit),
        sales=sales,
        sales_delta=_delta(Decimal(sales), Decimal(before_sales)),
        purchased_units=source.purchased,
        active_products=source.active_products,
        pending_positions=_number(latest, "pending_positions"),
        active_orders=sum(statuses.get(status, 0) for status in ACTIVE),
        shipped_orders=shipped,
        draft_orders=draft,
        suppliers=len(source.suppliers),
        average_order=_average(total, orders),
        out_of_stock=out_of_stock,
        top_suppliers=source.suppliers,
        top_products=_merged(current, "top_products", "amount"),
        top_brands=_merged(current, "top_brands", "amount"),
        categories=_items(latest, "catalog_categories"),
        recent=_items(latest, "recent_orders"),
        attention=Attention(drafts=draft, shipped=shipped, out_of_stock=out_of_stock),
    )


def _windows(
    rows: Sequence[AccountDaily], window: Window
) -> tuple[list[AccountDaily], list[AccountDaily]]:
    current = [row for row in rows if window.contains(row.day)]
    previous = [row for row in rows if window.previous_start <= row.day <= window.previous_end]
    return current, previous


def _number(latest: AccountDaily | None, field: str) -> int:
    return 0 if latest is None else int(getattr(latest, field))


def _items(latest: AccountDaily | None, field: str) -> tuple[dict[str, Any], ...]:
    return () if latest is None else tuple(getattr(latest, field))


def _average(total: Decimal, orders: int) -> Decimal:
    return Decimal() if orders == 0 else (total / orders).quantize(Decimal("0.01"))


def _status_counts(latest: AccountDaily | None) -> dict[str, int]:
    if latest is None:
        return {}
    return {str(status): int(count) for status, count in latest.status_counts.items()}


def _points(
    rows: Sequence[AccountDaily], start: date, end: date, period: StorePeriod, field: str
) -> tuple[Point, ...]:
    by_day = {row.day: getattr(row, field) for row in rows}
    if period is StorePeriod.ALL:
        first = min(by_day) if by_day else end
        months: dict[date, Decimal] = {}
        for day, value in by_day.items():
            months[day.replace(day=1)] = months.get(day.replace(day=1), Decimal()) + value
        return tuple(Point(day, months.get(day, Decimal())) for day in _months(first, end))
    return tuple(Point(day, by_day.get(day, Decimal())) for day in _days(start, end))


def _months(start: date, end: date) -> Iterable[date]:
    current = start.replace(day=1)
    while current <= end:
        yield current
        current = date(
            current.year + (1 if current.month == 12 else 0),
            1 if current.month == 12 else current.month + 1,
            1,
        )


def _days(start: date, end: date) -> Iterable[date]:
    day = start
    while day <= end:
        yield day
        day += timedelta(days=1)


def _delta(current: Decimal, previous: Decimal) -> float | None:
    if previous == 0:
        return None
    return float((current - previous) / previous * 100)


def _merged(
    rows: Sequence[AccountDaily], field: str, amount_field: str
) -> tuple[dict[str, Any], ...]:
    found: dict[str, dict[str, Any]] = {}
    for row in rows:
        for item in getattr(row, field):
            key = str(item["id"]) if "id" in item else str(item["key"])
            current = found.setdefault(key, {**item, amount_field: 0.0})
            current[amount_field] = current.get(amount_field, 0.0) + float(
                item.get(amount_field, 0)
            )
            for name in ("orders", "quantity", "count"):
                if name in item:
                    current[name] = current.get(name, 0) + int(item[name])
    return tuple(
        sorted(
            found.values(),
            key=lambda item: (-item.get(amount_field, 0), str(item.get("name", ""))),
        )
    )
