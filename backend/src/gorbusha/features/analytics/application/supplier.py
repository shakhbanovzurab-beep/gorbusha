"""The supplier dashboard read from the daily projection (G6.2)."""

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
from gorbusha.features.analytics.domain.windows import SupplierPeriod, Window, supplier_window
from gorbusha.features.analytics.infrastructure.records import AccountDaily, OrderFunnel
from gorbusha.features.workspaces.contracts.batches import PUBLIC_ACCOUNTS

STATUS_ORDER = ("sent", "processing", "packed", "shipped", "delivered", "cancelled")


@dataclass(frozen=True, slots=True)
class Point:
    """One chart point: a day or the first day of a month."""

    day: date
    amount: Decimal


@dataclass(frozen=True, slots=True)
class Catalogue:
    """The supplier's catalogue at the latest rebuilt day."""

    products: int
    out_of_stock: int
    fresh_at: datetime | None


@dataclass(frozen=True, slots=True)
class StatusRow:
    """Orders of one status in the period."""

    key: str
    count: int
    amount: Decimal


@dataclass(frozen=True, slots=True)
class SupplierDashboard:
    """Every number the supplier's dashboard shows, derived and reconciled."""

    period: SupplierPeriod
    points: tuple[Point, ...]
    total: Decimal
    previous: Decimal
    delta: float | None
    average_per_day: Decimal
    orders: int
    orders_delta: float | None
    average_order: Decimal
    average_order_delta: float | None
    buyers: int
    buyers_delta: float | None
    pending_orders: int
    active_products: int
    margin: Decimal
    catalogue: Catalogue
    statuses: tuple[StatusRow, ...]
    top_stores: tuple[dict[str, Any], ...]
    top_categories: tuple[dict[str, Any], ...]
    top_products: tuple[dict[str, Any], ...]
    top_brands: tuple[dict[str, Any], ...]


@dataclass(frozen=True, slots=True)
class _SupplierPeriod:
    """The rows and funnel of one request, before they are folded."""

    period: SupplierPeriod
    window: Window
    current: list[AccountDaily]
    previous: list[AccountDaily]
    funnel: list[OrderFunnel]
    top_stores: tuple[dict[str, Any], ...]


@dataclass(frozen=True, slots=True)
class _SupplierTotals:
    """The money and order totals of the requested and previous windows."""

    total: Decimal
    previous: Decimal
    orders: int
    previous_orders: int
    average_order: Decimal
    previous_average: Decimal


class SupplierDashboardReads:
    """Reads one supplier's days and lets the route shape the contract."""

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
        self, home: Home, account_id: UUID, period: SupplierPeriod, today: date | None = None
    ) -> SupplierDashboard:
        window = supplier_window(period, today or self._business.date_of(datetime.now(UTC)))
        rows, funnel = await self._load(home, account_id, window)
        current, previous = _split(rows, window)
        top_stores = _merged(current, "top_stores", "amount")
        top_stores = await _live_top_stores(self._transactions, self._ports, home, top_stores)
        return _dashboard(_SupplierPeriod(period, window, current, previous, funnel, top_stores))

    async def _load(
        self, home: Home, account_id: UUID, window: Window
    ) -> tuple[list[AccountDaily], list[OrderFunnel]]:
        """The account's daily rows around the window and the funnel inside it."""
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
            funnel = list(
                await session.scalars(
                    select(OrderFunnel).where(
                        OrderFunnel.account_id == account_id,
                        OrderFunnel.day >= window.start,
                        OrderFunnel.day <= window.end,
                    )
                )
            )
        return rows, funnel


def _split(
    rows: Sequence[AccountDaily], window: Window
) -> tuple[list[AccountDaily], list[AccountDaily]]:
    """The rows inside the window and the equal window immediately before it."""
    return (
        [row for row in rows if window.contains(row.day)],
        [row for row in rows if window.previous_start <= row.day <= window.previous_end],
    )


async def _live_top_stores(
    transactions: HomeTransactions,
    ports: PortDirectory | None,
    home: Home,
    top_stores: tuple[dict[str, Any], ...],
) -> tuple[dict[str, Any], ...]:
    """Replace the stored partner names with the live account names."""
    if ports is None or not top_stores:
        return top_stores
    ids = {UUID(str(item["id"])) for item in top_stores if "id" in item}
    async with transactions.begin(TenancyScope(home), read_only=True) as session:
        live = await ports.get(PUBLIC_ACCOUNTS).public_accounts(session, ids)
    return tuple(
        {**item, "name": live[UUID(str(item["id"]))].name}
        if "id" in item and UUID(str(item["id"])) in live
        else item
        for item in top_stores
    )


def _dashboard(source: _SupplierPeriod) -> SupplierDashboard:
    """Fold the loaded rows and funnel into the supplier dashboard facts."""
    totals = _totals(source.current, source.previous, source.period, source.window)
    latest = source.current[-1] if source.current else None
    catalogue = _catalogue(latest)
    statuses = _statuses(source.funnel)
    previous_buyers = len(_merged(source.previous, "top_stores", "amount"))
    pending = next((row.count for row in statuses if row.key == "sent"), 0)
    return SupplierDashboard(
        period=source.period,
        points=_points(source.current, source.window.start, source.window.end, source.period),
        total=totals.total,
        previous=totals.previous,
        delta=_delta(totals.total, totals.previous),
        average_per_day=(totals.total / _days_count(source)).quantize(Decimal("0.01")),
        orders=totals.orders,
        orders_delta=_delta(Decimal(totals.orders), Decimal(totals.previous_orders)),
        average_order=totals.average_order,
        average_order_delta=_delta(totals.average_order, totals.previous_average),
        buyers=len(source.top_stores),
        buyers_delta=_delta(Decimal(len(source.top_stores)), Decimal(previous_buyers)),
        pending_orders=pending,
        active_products=max(0, catalogue.products - catalogue.out_of_stock),
        margin=sum((row.margin for row in source.current), Decimal()),
        catalogue=catalogue,
        statuses=statuses,
        top_stores=source.top_stores,
        top_categories=_merged(source.current, "top_categories", "amount"),
        top_products=_merged(source.current, "top_products", "amount"),
        top_brands=_merged(source.current, "top_brands", "amount"),
    )


def _totals(
    current: Sequence[AccountDaily],
    previous: Sequence[AccountDaily],
    period: SupplierPeriod,
    window: Window,
) -> _SupplierTotals:
    """The money and order totals of the requested and previous windows."""
    total = sum((row.revenue for row in current), Decimal())
    before = sum((row.revenue for row in previous), Decimal())
    orders = sum(row.orders for row in current)
    previous_orders = sum(row.orders for row in previous)
    average = (total / orders).quantize(Decimal("0.01")) if orders else Decimal()
    previous_average = (
        (before / previous_orders).quantize(Decimal("0.01")) if previous_orders else Decimal()
    )
    return _SupplierTotals(total, before, orders, previous_orders, average, previous_average)


def _catalogue(latest: AccountDaily | None) -> Catalogue:
    return Catalogue(
        products=0 if latest is None else latest.catalog_products,
        out_of_stock=0 if latest is None else latest.out_of_stock,
        fresh_at=None if latest is None else latest.fresh_at,
    )


def _days_count(source: _SupplierPeriod) -> int:
    first = source.current[0].day if source.current else source.window.end
    return (
        (source.window.end - first).days + 1
        if source.period is SupplierPeriod.ALL
        else source.window.days
    )


def _points(
    rows: Sequence[AccountDaily], start: date, end: date, period: SupplierPeriod
) -> tuple[Point, ...]:
    by_day = {row.day: row.revenue for row in rows}
    if period is SupplierPeriod.DAY:
        return (Point(start, by_day.get(start, Decimal())),)
    if period in (SupplierPeriod.YEAR, SupplierPeriod.ALL):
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


def _statuses(rows: Sequence[OrderFunnel]) -> tuple[StatusRow, ...]:
    found: dict[str, list[Any]] = {}
    for row in rows:
        bucket = found.setdefault(row.status, [0, Decimal()])
        bucket[0] += row.count
        bucket[1] += row.amount
    return tuple(
        StatusRow(
            status, found.get(status, [0, Decimal()])[0], found.get(status, [0, Decimal()])[1]
        )
        for status in STATUS_ORDER
    )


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
            found.values(), key=lambda item: (-item.get(amount_field, 0), str(item.get("name", "")))
        )
    )
