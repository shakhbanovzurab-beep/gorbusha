"""Rebuilding the ecosystem's day from both homes (G6.4).

The operator reads one row per business day from the EU home. The rebuild reads each home
as the sweep role, combines the counts once, and writes the combined row: an order is
counted once, though its store and supplier see it in their own homes.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import delete

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.business_calendar import BusinessCalendar
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.analytics.infrastructure.records import EcosystemDaily
from gorbusha.features.catalog.contracts.analytics import CATALOG_ANALYTICS, MarketSnapshot
from gorbusha.features.orders.contracts.analytics import ORDERS_ANALYTICS, OrderSnapshot
from gorbusha.features.workspaces.contracts import (
    ACCOUNT_READER,
    AccountFacts,
    AccountKind,
    AccountStatus,
)

STATUS_ORDER = ("sent", "processing", "packed", "shipped", "delivered", "cancelled")
RECENT = 5
TOP = 5


@dataclass(slots=True)
class HomeEcosystem:
    """One home's counts for a day, before the two homes are combined."""

    stores: int = 0
    suppliers: int = 0
    orders: int = 0
    units: int = 0
    amount: Decimal = Decimal()
    new_stores: int = 0
    active_stores: int = 0
    paused_stores: int = 0
    pending_stores: int = 0
    verified_suppliers: int = 0
    products: int = 0
    in_stock: int = 0
    out_of_stock: int = 0
    no_stock: int = 0
    average_price: Decimal = Decimal()
    categories: dict[str, int] = field(default_factory=dict)
    statuses: dict[str, list[Any]] = field(default_factory=dict)
    store_rows: dict[UUID, dict[str, Any]] = field(default_factory=dict)
    supplier_rows: dict[UUID, dict[str, Any]] = field(default_factory=dict)
    recent: list[dict[str, Any]] = field(default_factory=list)
    drafts: int = 0
    new_incoming: int = 0
    in_transit: int = 0


class EcosystemProjector:
    """Reads both homes and writes the operator's combined daily row."""

    def __init__(
        self, transactions: HomeTransactions, ports: PortDirectory, business: BusinessCalendar
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._business = business

    async def rebuild_day(self, day: date) -> int:
        """Replace the ecosystem row of one business day; how many accounts were read."""
        combined = HomeEcosystem()
        accounts = 0
        for home in Home:
            metrics = await self._read(home, day)
            accounts += len(metrics.store_rows) + len(metrics.supplier_rows)
            _combine(combined, metrics)
        _finalize(combined)
        async with self._transactions.begin(TenancyScope(Home.EU), sweep=True) as session:
            await session.execute(delete(EcosystemDaily).where(EcosystemDaily.day == day))
            session.add(_row(day, combined, datetime.now(UTC)))
        return accounts

    async def rebuild_range(self, start: date, end: date) -> list[int]:
        """Rebuild every business day of the range, oldest first."""
        return [await self.rebuild_day(day) for day in _days(start, end)]

    async def _read(self, home: Home, day: date) -> HomeEcosystem:
        start = self._business.midnight(day)
        end = self._business.midnight(day + timedelta(days=1))
        async with self._transactions.begin(
            TenancyScope(home), read_only=True, sweep=True
        ) as session:
            accounts = await self._ports.get(ACCOUNT_READER).all_accounts(session)
            orders = await self._ports.get(ORDERS_ANALYTICS).created_between(session, start, end)
            market = await self._ports.get(CATALOG_ANALYTICS).market_snapshot(session)
            supplier_ids = [row.org_id for row in accounts if row.kind is AccountKind.SUPPLIER]
            store_ids = [row.org_id for row in accounts if row.kind is AccountKind.STORE]
            products = await self._ports.get(CATALOG_ANALYTICS).supplier_product_counts(
                session, supplier_ids
            )
            drafts = await self._ports.get(ORDERS_ANALYTICS).draft_counts(session, store_ids)
        return _home(_Sources(day, accounts, orders, market, products, drafts), self._business)


@dataclass(frozen=True, slots=True)
class _Sources:
    """What one home's ports returned for the day."""

    day: date
    accounts: Sequence[AccountFacts]
    orders: Sequence[OrderSnapshot]
    market: MarketSnapshot
    products: Mapping[UUID, int]
    drafts: Mapping[UUID, int]


def _home(sources: _Sources, business: BusinessCalendar) -> HomeEcosystem:
    metrics = HomeEcosystem()
    by_id = {row.org_id: row for row in sources.accounts}
    _count_accounts(metrics, sources.accounts, sources.day, business)
    _catalog(metrics, sources.market)
    metrics.drafts = sum(sources.drafts.values())
    for order in sources.orders:
        _order(metrics, order)
        _store_row(metrics, by_id.get(order.store_org_id), order)
        _supplier_row(metrics, by_id.get(order.supplier_org_id), order, sources.products)
    metrics.recent.sort(key=lambda row: row["created_at"], reverse=True)
    del metrics.recent[RECENT:]
    return metrics


def _count_accounts(
    metrics: HomeEcosystem,
    accounts: Sequence[AccountFacts],
    day: date,
    business: BusinessCalendar,
) -> None:
    stores = [row for row in accounts if row.kind is AccountKind.STORE]
    suppliers = [row for row in accounts if row.kind is AccountKind.SUPPLIER]
    metrics.stores = len(stores)
    metrics.suppliers = len(suppliers)
    metrics.new_stores = sum(1 for row in stores if _created_on(row, day, business))
    metrics.active_stores = sum(1 for row in stores if row.status is AccountStatus.ACTIVE)
    metrics.paused_stores = sum(1 for row in stores if row.status is AccountStatus.PAUSED)
    metrics.pending_stores = sum(1 for row in stores if row.status is AccountStatus.PENDING)
    metrics.verified_suppliers = sum(1 for row in suppliers if _verified(row))


def _created_on(account: AccountFacts, day: date, business: BusinessCalendar) -> bool:
    return account.created_at is not None and business.date_of(account.created_at) == day


def _verified(account: AccountFacts) -> bool:
    return account.supplier is not None and account.supplier.directory_status.value == "verified"


def _catalog(metrics: HomeEcosystem, market: MarketSnapshot) -> None:
    metrics.products = market.products
    metrics.in_stock = market.in_stock
    metrics.out_of_stock = market.out_of_stock
    metrics.no_stock = market.no_stock
    metrics.average_price = market.average_price
    metrics.categories = dict(market.categories)


def _order(metrics: HomeEcosystem, order: OrderSnapshot) -> None:
    bucket = metrics.statuses.setdefault(order.status, [0, Decimal()])
    bucket[0] += 1
    bucket[1] += order.amount
    if order.status == "cancelled":
        return
    metrics.orders += 1
    metrics.units += order.units
    metrics.amount += order.amount
    metrics.new_incoming += 1 if order.status == "sent" else 0
    metrics.in_transit += 1 if order.status == "shipped" else 0
    metrics.recent.append(_recent(order))


def _store_row(metrics: HomeEcosystem, account: AccountFacts | None, order: OrderSnapshot) -> None:
    row = metrics.store_rows.setdefault(
        order.store_org_id, _account_row(account, order.store_org_id, order.store_name)
    )
    row["orders"] += 1
    row["revenue"] += float(order.amount)


def _supplier_row(
    metrics: HomeEcosystem,
    account: AccountFacts | None,
    order: OrderSnapshot,
    products: Mapping[UUID, int],
) -> None:
    row = metrics.supplier_rows.setdefault(
        order.supplier_org_id,
        _account_row(account, order.supplier_org_id, order.supplier_name),
    )
    row["orders"] += 1
    row["amount"] += float(order.amount)
    row["products"] = int(products.get(order.supplier_org_id, 0))
    if account is not None and account.supplier is not None:
        row["rating"] = float(account.supplier.rating)
        row["delivery_days"] = account.supplier.delivery_days


def _account_row(account: AccountFacts | None, account_id: UUID, fallback: str) -> dict[str, Any]:
    return {
        "id": str(account_id),
        "name": fallback if account is None else account.name,
        "city": "" if account is None else account.city,
        "status": "active" if account is None else account.status.value,
        "plan": None if account is None or account.plan_id is None else str(account.plan_id),
        "orders": 0,
        "revenue": 0.0,
        "amount": 0.0,
        "products": 0,
        "rating": 0.0,
        "delivery_days": 0,
    }


def _recent(order: OrderSnapshot) -> dict[str, Any]:
    return {
        "id": str(order.id),
        "number": order.number,
        "store": order.store_name,
        "supplier": order.supplier_name,
        "amount": float(order.amount),
        "status": order.status,
        "created_at": order.created_at.isoformat(),
    }


def _combine(target: HomeEcosystem, source: HomeEcosystem) -> None:
    for name in (
        "stores",
        "suppliers",
        "orders",
        "units",
        "new_stores",
        "active_stores",
        "paused_stores",
        "pending_stores",
        "verified_suppliers",
        "products",
        "in_stock",
        "out_of_stock",
        "no_stock",
        "drafts",
        "new_incoming",
        "in_transit",
    ):
        setattr(target, name, getattr(target, name) + getattr(source, name))
    target.amount += source.amount
    target.average_price += source.average_price * source.products
    for key, count in source.categories.items():
        target.categories[key] = target.categories.get(key, 0) + count
    for key, bucket in source.statuses.items():
        current = target.statuses.setdefault(key, [0, Decimal()])
        current[0] += bucket[0]
        current[1] += bucket[1]
    _merge(target.store_rows, source.store_rows, "revenue")
    _merge(target.supplier_rows, source.supplier_rows, "amount")
    target.recent.extend(source.recent)


def _merge(
    target: dict[UUID, dict[str, Any]],
    source: dict[UUID, dict[str, Any]],
    amount_field: str,
) -> None:
    for key, row in source.items():
        current = target.setdefault(key, {**row, amount_field: 0.0, "orders": 0})
        current["orders"] += row["orders"]
        current[amount_field] = current.get(amount_field, 0.0) + row[amount_field]


def _finalize(metrics: HomeEcosystem) -> None:
    if metrics.products:
        metrics.average_price = (metrics.average_price / metrics.products).quantize(Decimal("0.01"))
    metrics.store_rows = dict(
        sorted(metrics.store_rows.items(), key=lambda item: -item[1]["revenue"])[:TOP]
    )
    metrics.supplier_rows = dict(
        sorted(metrics.supplier_rows.items(), key=lambda item: -item[1]["amount"])[:TOP]
    )
    metrics.recent.sort(key=lambda row: row["created_at"], reverse=True)
    del metrics.recent[RECENT:]


def _row(day: date, metrics: HomeEcosystem, now: datetime) -> EcosystemDaily:
    detail = {
        "new_incoming": metrics.new_incoming,
        "drafts": metrics.drafts,
        "in_transit": metrics.in_transit,
        "out_of_stock": metrics.out_of_stock,
        "paused_stores": metrics.paused_stores,
    }
    return EcosystemDaily(
        day=day,
        stores=metrics.stores,
        suppliers=metrics.suppliers,
        orders=metrics.orders,
        units=metrics.units,
        amount=metrics.amount,
        catalog_products=metrics.products,
        out_of_stock=metrics.out_of_stock,
        attention=sum(detail.values()),
        new_stores=metrics.new_stores,
        active_stores=metrics.active_stores,
        paused_stores=metrics.paused_stores,
        pending_stores=metrics.pending_stores,
        verified_suppliers=metrics.verified_suppliers,
        in_stock=metrics.in_stock,
        no_stock=metrics.no_stock,
        average_price=metrics.average_price,
        categories=[
            {"key": key, "count": count}
            for key, count in sorted(
                metrics.categories.items(), key=lambda item: (-item[1], item[0])
            )
        ],
        status_rows=[
            {
                "key": status,
                "count": metrics.statuses.get(status, [0, Decimal()])[0],
                "amount": float(metrics.statuses.get(status, [0, Decimal()])[1]),
            }
            for status in STATUS_ORDER
        ],
        store_rows=list(metrics.store_rows.values()),
        supplier_rows=list(metrics.supplier_rows.values()),
        recent=metrics.recent,
        attention_detail=detail,
        updated_at=now,
    )


def _days(start: date, end: date) -> Iterable[date]:
    day = start
    while day <= end:
        yield day
        day += timedelta(days=1)
