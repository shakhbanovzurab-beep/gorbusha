"""Rebuilding a business day from orders, the catalogue and sales (G6.1)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.business_calendar import BusinessCalendar
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.analytics.application.projection_lists import (
    attach_recent,
    attach_sales,
    brand_amounts,
)
from gorbusha.features.analytics.application.projection_lists import (
    average as _average,
)
from gorbusha.features.analytics.application.projection_lists import (
    categories as _categories,
)
from gorbusha.features.analytics.application.projection_lists import (
    days as _days,
)
from gorbusha.features.analytics.application.projection_lists import (
    products as _products,
)
from gorbusha.features.analytics.application.projection_lists import (
    top as _top,
)
from gorbusha.features.analytics.infrastructure.records import (
    AccountDaily,
    CatalogHealth,
    OrderFunnel,
)
from gorbusha.features.catalog.contracts.analytics import (
    CATALOG_ANALYTICS,
    MarketSnapshot,
    SupplierCatalogSnapshot,
)
from gorbusha.features.orders.contracts.analytics import ORDERS_ANALYTICS, OrderSnapshot
from gorbusha.features.sales.contracts.analytics import SALES_ANALYTICS, StoreSalesTotals
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountFacts, AccountKind

STATUS_ORDER = ("sent", "processing", "packed", "shipped", "delivered", "cancelled")
LIMIT_STORES = 50
LIMIT_PRODUCTS = 10
LIMIT_RECENT = 5


@dataclass(slots=True)
class _Aggregate:
    """One supplier's or store's numbers for the day."""

    orders: int = 0
    amount: Decimal = Decimal()
    cost: Decimal = Decimal()
    statuses: dict[str, dict[str, Any]] = field(default_factory=dict)
    partners: dict[UUID, dict[str, Any]] = field(default_factory=dict)
    products: dict[UUID, dict[str, Any]] = field(default_factory=dict)
    categories: dict[str, Decimal] = field(default_factory=dict)
    brands: dict[str, Decimal] = field(default_factory=dict)
    sales_products: dict[str, dict[str, Any]] = field(default_factory=dict)
    sale_brands: dict[str, Decimal] = field(default_factory=dict)
    positions: int = 0
    recent: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class RebuildResult:
    """What one rebuild wrote, for the task's log line."""

    day: date
    accounts: int
    funnel: int
    catalog: int


@dataclass(frozen=True, slots=True)
class _DayContext:
    """What the source ports returned for one business day."""

    day: date
    accounts: Mapping[UUID, AccountFacts]
    catalogs: Mapping[UUID, SupplierCatalogSnapshot]
    current: Mapping[UUID, Mapping[str, int]]
    drafts: Mapping[UUID, int]
    sales: Mapping[UUID, StoreSalesTotals]
    market: MarketSnapshot
    now: datetime


class AnalyticsProjector:
    """Rebuilds daily account rows from the slices that own the facts."""

    def __init__(
        self, transactions: HomeTransactions, ports: PortDirectory, business: BusinessCalendar
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._business = business

    async def rebuild_day(self, home: Home, day: date) -> RebuildResult:
        """Replace one business day's rows with what the sources say now."""
        start, end = self._window(day)
        async with self._transactions.begin(TenancyScope(home), sweep=True) as session:
            orders = await self._ports.get(ORDERS_ANALYTICS).created_between(session, start, end)
            sales = await self._ports.get(SALES_ANALYTICS).totals_between(session, start, end)
            changed = await self._ports.get(CATALOG_ANALYTICS).supplier_ids_changed(
                session, start, end
            )
            market = await self._ports.get(CATALOG_ANALYTICS).market_snapshot(session)
            accounts = {
                row.org_id: row
                for row in await self._ports.get(ACCOUNT_READER).all_accounts(session)
            }
            existing = set(
                await session.scalars(
                    select(AccountDaily.account_id).where(AccountDaily.day == day)
                )
            )
            stores, suppliers = _group(orders, accounts, existing, sales, changed)
            supplier_ids = {account for account in suppliers if account in accounts}
            catalogs = await self._ports.get(CATALOG_ANALYTICS).supplier_snapshots(
                session, supplier_ids
            )
            product_ids = {item.product_id for order in orders for item in order.items}
            catalog = self._ports.get(CATALOG_ANALYTICS)
            categories = await catalog.product_categories(session, product_ids)
            brands = await catalog.product_brands(session, product_ids)
            _attach_categories(suppliers, categories)
            for aggregate in suppliers.values():
                aggregate.brands = brand_amounts(aggregate.products, dict(brands))
            sale_lines = await self._ports.get(SALES_ANALYTICS).lines_between(session, start, end)
            sku_brands = await catalog.brands_for_skus(session, {line.sku for line in sale_lines})
            attach_sales(stores, sale_lines, sku_brands)
            attach_recent(stores, orders)
            current = await self._current_statuses(session, stores, suppliers)
            drafts = await self._ports.get(ORDERS_ANALYTICS).draft_counts(session, stores)
            now = datetime.now(tz=start.tzinfo)
            rows = _account_rows(
                stores,
                suppliers,
                _DayContext(
                    day=day,
                    accounts=accounts,
                    catalogs=catalogs,
                    current=current,
                    drafts=drafts,
                    sales=sales,
                    market=market,
                    now=now,
                ),
            )
            funnel = _funnel_rows(day, stores, suppliers, accounts)
            health = _health_rows(day, suppliers, catalogs)
            await session.execute(delete(OrderFunnel).where(OrderFunnel.day == day))
            await session.execute(delete(CatalogHealth).where(CatalogHealth.day == day))
            await session.execute(delete(AccountDaily).where(AccountDaily.day == day))
            session.add_all([*rows, *funnel, *health])
        return RebuildResult(day=day, accounts=len(rows), funnel=len(funnel), catalog=len(health))

    async def rebuild_range(self, home: Home, start: date, end: date) -> list[RebuildResult]:
        """Rebuild every business day of the range, oldest first."""
        days = _days(start, end)
        return [await self.rebuild_day(home, day) for day in days]

    def _window(self, day: date) -> tuple[datetime, datetime]:
        first = self._business.midnight(day)
        return first, self._business.midnight(day + timedelta(days=1))

    async def _current_statuses(
        self,
        session: AsyncSession,
        stores: dict[UUID, _Aggregate],
        suppliers: dict[UUID, _Aggregate],
    ) -> dict[UUID, Mapping[str, int]]:
        orders = self._ports.get(ORDERS_ANALYTICS)
        found = dict(await orders.status_counts(session, stores, as_supplier=False))
        found.update(await orders.status_counts(session, suppliers, as_supplier=True))
        return found


def _group(
    orders: Sequence[OrderSnapshot],
    accounts: dict[UUID, AccountFacts],
    existing: set[UUID],
    sales: Mapping[UUID, StoreSalesTotals],
    changed: Sequence[UUID],
) -> tuple[dict[UUID, _Aggregate], dict[UUID, _Aggregate]]:
    stores = _existing(existing, accounts, AccountKind.STORE)
    suppliers = _existing(existing, accounts, AccountKind.SUPPLIER)
    stores.update({account: _Aggregate() for account in sales})
    for account in changed:
        if account in accounts and accounts[account].kind is AccountKind.SUPPLIER:
            suppliers.setdefault(account, _Aggregate())
    for order in orders:
        if order.store_org_id != order.supplier_org_id:
            _apply_order(order, stores, suppliers)
    return stores, suppliers


def _existing(
    accounts: set[UUID], known: dict[UUID, AccountFacts], kind: AccountKind
) -> dict[UUID, _Aggregate]:
    """The accounts of one kind that already have a row on this day."""
    return {
        account: _Aggregate()
        for account in accounts
        if account in known and known[account].kind is kind
    }


def _apply_order(
    order: OrderSnapshot,
    stores: dict[UUID, _Aggregate],
    suppliers: dict[UUID, _Aggregate],
) -> None:
    """Fold one order into its store and supplier aggregates."""
    store = stores.setdefault(order.store_org_id, _Aggregate())
    supplier = suppliers.setdefault(order.supplier_org_id, _Aggregate())
    for aggregate in (store, supplier):
        bucket = aggregate.statuses.setdefault(order.status, {"count": 0, "amount": Decimal()})
        bucket["count"] += 1
        bucket["amount"] += order.amount
    if order.status == "cancelled":
        return
    store.orders += 1
    store.amount += order.amount
    supplier.orders += 1
    supplier.amount += order.amount
    supplier.cost += order.cost
    if order.status != "delivered":
        store.positions += sum(item.quantity for item in order.items)
    _partner(supplier.partners, order.store_org_id, order.store_name, order.amount)
    _partner(store.partners, order.supplier_org_id, order.supplier_name, order.amount)
    for item in order.items:
        product = supplier.products.setdefault(
            item.product_id,
            {"id": str(item.product_id), "name": item.name, "sku": item.sku,
             "quantity": 0, "amount": 0.0},
        )  # fmt: skip
        product["quantity"] += item.quantity
        product["amount"] += float(item.price * item.quantity)


def _partner(
    partners: dict[UUID, dict[str, Any]], account: UUID, name: str, amount: Decimal
) -> None:
    row = partners.setdefault(
        account, {"id": str(account), "name": name, "orders": 0, "amount": 0.0}
    )
    row["orders"] += 1
    row["amount"] += float(amount)


def _attach_categories(suppliers: dict[UUID, _Aggregate], categories: Mapping[UUID, str]) -> None:
    for aggregate in suppliers.values():
        for product_id, product in aggregate.products.items():
            category = categories.get(product_id, "accessories")
            aggregate.categories[category] = aggregate.categories.get(
                category, Decimal()
            ) + Decimal(str(product["amount"]))


def _account_rows(
    stores: dict[UUID, _Aggregate],
    suppliers: dict[UUID, _Aggregate],
    context: _DayContext,
) -> list[AccountDaily]:
    rows: list[AccountDaily] = []
    for account, aggregate in stores.items():
        if (
            account not in context.accounts
            or context.accounts[account].kind is not AccountKind.STORE
        ):
            continue
        totals = context.sales.get(account)
        revenue = Decimal() if totals is None else totals.revenue
        margin = Decimal() if totals is None else totals.margin
        rows.append(
            AccountDaily(
                account_id=account,
                day=context.day,
                orders=aggregate.orders,
                draft_orders=context.drafts.get(account, 0),
                sales=0 if totals is None else totals.count,
                pending_positions=aggregate.positions,
                revenue=revenue,
                purchases=aggregate.amount,
                average_order=_average(aggregate.amount, aggregate.orders),
                margin=margin,
                catalog_products=context.market.products,
                out_of_stock=context.market.out_of_stock,
                fresh_at=None,
                status_counts=dict(context.current.get(account, {})),
                top_stores=[],
                top_categories=[],
                top_products=_products(aggregate.sales_products),
                top_brands=_categories(aggregate.sale_brands),
                top_suppliers=_top(aggregate.partners),
                recent_orders=aggregate.recent,
                catalog_categories=[
                    {"key": key, "count": value} for key, value in context.market.categories
                ],
                updated_at=context.now,
            )
        )
    for account, aggregate in suppliers.items():
        if (
            account not in context.accounts
            or context.accounts[account].kind is not AccountKind.SUPPLIER
        ):
            continue
        catalog = context.catalogs.get(account)
        margin = aggregate.amount - aggregate.cost
        rows.append(
            AccountDaily(
                account_id=account,
                day=context.day,
                orders=aggregate.orders,
                draft_orders=0,
                sales=0,
                pending_positions=0,
                revenue=aggregate.amount,
                purchases=Decimal(),
                average_order=_average(aggregate.amount, aggregate.orders),
                margin=max(margin, Decimal()),
                catalog_products=0 if catalog is None else catalog.products,
                out_of_stock=0 if catalog is None else catalog.out_of_stock,
                fresh_at=None if catalog is None else catalog.last_import_at,
                status_counts=dict(context.current.get(account, {})),
                top_stores=_top(aggregate.partners),
                top_categories=_categories(aggregate.categories),
                top_products=_products(aggregate.products),
                top_brands=_categories(aggregate.brands),
                top_suppliers=[],
                recent_orders=[],
                catalog_categories=[],
                updated_at=context.now,
            )
        )
    return rows


def _funnel_rows(
    day: date,
    stores: dict[UUID, _Aggregate],
    suppliers: dict[UUID, _Aggregate],
    accounts: dict[UUID, AccountFacts],
) -> list[OrderFunnel]:
    rows: list[OrderFunnel] = []
    for account, aggregate in {**stores, **suppliers}.items():
        if account not in accounts:
            continue
        for status in STATUS_ORDER:
            bucket = aggregate.statuses.get(status)
            if bucket is None:
                continue
            rows.append(
                OrderFunnel(
                    account_id=account,
                    day=day,
                    status=status,
                    count=bucket["count"],
                    amount=bucket["amount"],
                )
            )
    return rows


def _health_rows(
    day: date,
    suppliers: dict[UUID, _Aggregate],
    catalogs: Mapping[UUID, SupplierCatalogSnapshot],
) -> list[CatalogHealth]:
    return [
        CatalogHealth(
            account_id=account,
            day=day,
            products=0 if catalog is None else catalog.products,
            in_stock=0 if catalog is None else catalog.in_stock,
            out_of_stock=0 if catalog is None else catalog.out_of_stock,
            no_stock=0 if catalog is None else catalog.no_stock,
            last_import_at=None if catalog is None else catalog.last_import_at,
        )
        for account, catalog in ((account, catalogs.get(account)) for account in suppliers)
    ]
