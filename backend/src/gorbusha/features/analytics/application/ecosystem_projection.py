"""Rebuilding the ecosystem's day from both homes (G6.4).

The operator reads one row per business day from the EU home. The rebuild reads each home
as the sweep role, combines the counts once, and writes the combined row: an order is
counted once, though its store and supplier see it in their own homes.
"""

from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import delete, text

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.business_calendar import BusinessCalendar
from gorbusha.core.kernel.homes import Home, active_homes
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.analytics.application.ecosystem_projection_model import (
    HomeEcosystem,
    _combine,
    _finalize,
    _home,
    _Sources,
)
from gorbusha.features.analytics.infrastructure.records import EcosystemDaily
from gorbusha.features.catalog.contracts.analytics import CATALOG_ANALYTICS
from gorbusha.features.files.domain.quota import DEFAULT_FILE_MANAGER_GB, GIB
from gorbusha.features.orders.contracts.analytics import ORDERS_ANALYTICS
from gorbusha.features.sales.contracts.analytics import SALES_ANALYTICS
from gorbusha.features.workspaces.contracts import (
    ACCOUNT_READER,
    AccountKind,
)

STATUS_ORDER = ("sent", "processing", "packed", "shipped", "delivered", "cancelled")
RECENT = 5
TOP = 5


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
        for home in active_homes():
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
            sales = await self._ports.get(SALES_ANALYTICS).totals_between(session, start, end)
            facts = (
                (
                    await session.execute(
                        text("SELECT * FROM analytics_ecosystem_metrics(:start, :end, :limit)"),
                        {"start": start, "end": end, "limit": DEFAULT_FILE_MANAGER_GB * GIB},
                    )
                )
                .mappings()
                .one()
            )
            metrics = {
                "sales": int(facts["sales"]),
                "sales_revenue": float(facts["sales_revenue"]),
                "sales_profit": float(facts["sales_profit"]),
                "refunds": int(facts["refunds"]),
                "refund_amount": float(facts["refund_amount"]),
                "users_total": int(facts["users_total"]),
                "users_new": int(facts["users_new"]),
                "users_active": int(facts["users_active"]),
                "storage_used": int(facts["storage_used"]),
                "storage_files": int(facts["storage_files"]),
                "storage_over_80": int(facts["storage_over_80"]),
                "storage_over_90": int(facts["storage_over_90"]),
                "storage_over_100": int(facts["storage_over_100"]),
                "leo_requests": int(facts["leo_requests"]),
                "leo_failed": int(facts["leo_failed"]),
                "leo_active_users": int(facts["leo_active_users"]),
                "leo_cost_usd": float(facts["leo_cost_usd"]),
                "leo_cost_rub": None
                if facts["leo_cost_rub"] is None
                else float(facts["leo_cost_rub"]),
                "leo_input_tokens": int(facts["leo_input_tokens"]),
                "leo_output_tokens": int(facts["leo_output_tokens"]),
                "leo_cached_tokens": int(facts["leo_cached_tokens"]),
                "leo_audio_tokens": int(facts["leo_audio_tokens"]),
                "leo_image_tokens": int(facts["leo_image_tokens"]),
            }
        return _home(
            _Sources(day, accounts, orders, market, products, drafts, sales, metrics),
            self._business,
        )


def _days(start: date, end: date) -> Iterable[date]:
    day = start
    while day <= end:
        yield day
        day += timedelta(days=1)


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
        metrics=metrics.metrics,
        updated_at=now,
    )
