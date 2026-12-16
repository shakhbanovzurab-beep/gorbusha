"""Rebuilding a business day from orders, the catalogue and sales (G6.1)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.business_calendar import BusinessCalendar
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.analytics.application.projection_lists import (
    attach_recent,
    attach_sales,
    brand_amounts,
)
from gorbusha.features.analytics.application.projection_lists import days as _days
from gorbusha.features.analytics.application.projection_rows import (
    DayAggregate,
    DayContext,
    account_rows,
    funnel_rows,
    health_rows,
)
from gorbusha.features.analytics.infrastructure.records import (
    AccountDaily,
    CatalogHealth,
    OrderFunnel,
)
from gorbusha.features.catalog.contracts.analytics import CATALOG_ANALYTICS
from gorbusha.features.orders.contracts.analytics import ORDERS_ANALYTICS, OrderSnapshot
from gorbusha.features.sales.contracts.analytics import SALES_ANALYTICS, StoreSalesTotals
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountFacts, AccountKind


@dataclass(frozen=True, slots=True)
class RebuildResult:
    """What one rebuild wrote, for the task's log line."""

    day: date
    accounts: int
    funnel: int
    catalog: int


class AnalyticsProjector:
    """Rebuilds daily account rows from the slices that own the facts."""

    def __init__(
        self, transactions: Transactions, ports: PortDirectory, business: BusinessCalendar
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._business = business

    async def rebuild_day(self, day: date) -> RebuildResult:
        """Replace one business day's rows with what the sources say now."""
        start, end = self._window(day)
        async with self._transactions.begin(TenancyScope(), sweep=True) as session:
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
            attach_recent(stores, [order for order in orders if not order.store_deleted])
            current = await self._current_statuses(session, stores, suppliers)
            drafts = await self._ports.get(ORDERS_ANALYTICS).draft_counts(session, stores)
            now = datetime.now(tz=start.tzinfo)
            rows = account_rows(
                stores,
                suppliers,
                DayContext(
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
            funnel = funnel_rows(day, stores, suppliers, accounts)
            health = health_rows(day, suppliers, catalogs)
            await session.execute(delete(OrderFunnel).where(OrderFunnel.day == day))
            await session.execute(delete(CatalogHealth).where(CatalogHealth.day == day))
            await session.execute(delete(AccountDaily).where(AccountDaily.day == day))
            session.add_all([*rows, *funnel, *health])
        return RebuildResult(day=day, accounts=len(rows), funnel=len(funnel), catalog=len(health))

    async def rebuild_range(self, start: date, end: date) -> list[RebuildResult]:
        """Rebuild every business day of the range, oldest first."""
        days = _days(start, end)
        return [await self.rebuild_day(day) for day in days]

    def _window(self, day: date) -> tuple[datetime, datetime]:
        first = self._business.midnight(day)
        return first, self._business.midnight(day + timedelta(days=1))

    async def _current_statuses(
        self,
        session: AsyncSession,
        stores: dict[UUID, DayAggregate],
        suppliers: dict[UUID, DayAggregate],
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
) -> tuple[dict[UUID, DayAggregate], dict[UUID, DayAggregate]]:
    stores = _existing(existing, accounts, AccountKind.STORE)
    suppliers = _existing(existing, accounts, AccountKind.SUPPLIER)
    stores.update({account: DayAggregate() for account in sales})
    for account in changed:
        if account in accounts and accounts[account].kind is AccountKind.SUPPLIER:
            suppliers.setdefault(account, DayAggregate())
    for order in orders:
        if order.store_org_id != order.supplier_org_id:
            _apply_order(order, stores, suppliers)
    return stores, suppliers


def _existing(
    accounts: set[UUID], known: dict[UUID, AccountFacts], kind: AccountKind
) -> dict[UUID, DayAggregate]:
    """The accounts of one kind that already have a row on this day."""
    return {
        account: DayAggregate()
        for account in accounts
        if account in known and known[account].kind is kind
    }


def _apply_order(
    order: OrderSnapshot,
    stores: dict[UUID, DayAggregate],
    suppliers: dict[UUID, DayAggregate],
) -> None:
    """Fold one order into the aggregates of the sides that still see it."""
    if not order.store_deleted:
        store = stores.setdefault(order.store_org_id, DayAggregate())
        _status_bucket(store, order)
        if order.status != "cancelled":
            store.orders += 1
            store.amount += order.amount
            if order.status != "delivered":
                store.positions += sum(item.quantity for item in order.items)
            _partner(store.partners, order.supplier_org_id, order.supplier_name, order.amount)
    if not order.supplier_deleted:
        supplier = suppliers.setdefault(order.supplier_org_id, DayAggregate())
        _status_bucket(supplier, order)
        if order.status != "cancelled":
            supplier.orders += 1
            supplier.amount += order.amount
            supplier.cost += order.cost
            _partner(supplier.partners, order.store_org_id, order.store_name, order.amount)
            for item in order.items:
                product = supplier.products.setdefault(
                    item.product_id,
                    {"id": str(item.product_id), "name": item.name, "sku": item.sku,
                     "quantity": 0, "amount": 0.0},
                )  # fmt: skip
                product["quantity"] += item.quantity
                product["amount"] += float(item.price * item.quantity)


def _status_bucket(aggregate: DayAggregate, order: OrderSnapshot) -> None:
    bucket = aggregate.statuses.setdefault(order.status, {"count": 0, "amount": Decimal()})
    bucket["count"] += 1
    bucket["amount"] += order.amount


def _partner(
    partners: dict[UUID, dict[str, Any]], account: UUID, name: str, amount: Decimal
) -> None:
    row = partners.setdefault(
        account, {"id": str(account), "name": name, "orders": 0, "amount": 0.0}
    )
    row["orders"] += 1
    row["amount"] += float(amount)


def _attach_categories(suppliers: dict[UUID, DayAggregate], categories: Mapping[UUID, str]) -> None:
    for aggregate in suppliers.values():
        for product_id, product in aggregate.products.items():
            category = categories.get(product_id, "accessories")
            aggregate.categories[category] = aggregate.categories.get(
                category, Decimal()
            ) + Decimal(str(product["amount"]))
