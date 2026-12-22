"""Comparing a projected day with its source and repairing a drift (G6.5)."""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.business_calendar import BusinessCalendar
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.analytics.application.projection import AnalyticsProjector
from gorbusha.features.analytics.contracts import ProjectionDrift
from gorbusha.features.analytics.infrastructure.metrics import AnalyticsMetrics
from gorbusha.features.analytics.infrastructure.records import AccountDaily, ProjectionState
from gorbusha.features.orders.contracts.analytics import ORDERS_ANALYTICS, OrderSnapshot
from gorbusha.features.sales.contracts.analytics import SALES_ANALYTICS, StoreSalesTotals
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountFacts, AccountKind

STATE_NAME = "analytics.reconcile"
TOLERANCE = Decimal("0.005")
log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class ReconcilerParts:
    """What the reconciler writes and counts: the projector, the outbox and its metric."""

    projector: AnalyticsProjector
    outbox: EventOutbox
    metrics: AnalyticsMetrics


@dataclass(frozen=True, slots=True)
class Expected:
    """The source's numbers for one account's day."""

    orders: int = 0
    purchases: Decimal = Decimal()
    revenue: Decimal = Decimal()


class AnalyticsReconciler:
    """Checks each day's accounts against orders and sales, alerts and rebuilds a drift."""

    def __init__(
        self,
        transactions: Transactions,
        ports: PortDirectory,
        parts: ReconcilerParts,
        business: BusinessCalendar,
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._projector = parts.projector
        self._outbox = parts.outbox
        self._metrics = parts.metrics
        self._business = business

    async def reconcile_range(self, days: int) -> int:
        """Check the last `days` business days; how many account-days disagreed."""
        today = self._business.date_of(datetime.now(UTC))
        drifted = 0
        for offset in range(days):
            drifted += await self._reconcile_day(today - timedelta(days=offset))
        if drifted == 0:
            async with self._transactions.begin(TenancyScope()) as session:
                await _state(session, "ok", today, {"checked_days": days})
        return drifted

    async def _reconcile_day(self, day: date) -> int:
        accounts, rows, expected = await self._compare(day)
        mismatched = _mismatches(accounts, rows, expected)
        if not mismatched:
            return 0
        await self._alert(day, mismatched)
        await self._projector.rebuild_day(day)
        log.warning(
            "День аналитики расходился с источником и пересобран",
            day=day.isoformat(),
            accounts=len(mismatched),
        )
        return len(mismatched)

    async def _compare(
        self, day: date
    ) -> tuple[dict[UUID, AccountFacts], dict[UUID, AccountDaily], dict[UUID, Expected]]:
        start = self._business.midnight(day)
        end = self._business.midnight(day + timedelta(days=1))
        async with self._transactions.begin(TenancyScope(), read_only=True, sweep=True) as session:
            accounts = {
                row.org_id: row
                for row in await self._ports.get(ACCOUNT_READER).all_accounts(session)
            }
            rows = {
                row.account_id: row
                for row in await session.scalars(
                    select(AccountDaily).where(AccountDaily.day == day)
                )
            }
            orders = await self._ports.get(ORDERS_ANALYTICS).created_between(session, start, end)
            sales = await self._ports.get(SALES_ANALYTICS).totals_between(session, start, end)
        return accounts, rows, expected_numbers(accounts, orders, sales)

    async def _alert(self, day: date, accounts: Sequence[UUID]) -> None:
        self._metrics.drifted(len(accounts))
        detail = {
            "day": day.isoformat(),
            "accounts": [str(account) for account in accounts[:20]],
            "count": len(accounts),
        }
        async with self._transactions.begin(TenancyScope()) as session:
            await _state(session, "drift", day, detail)
            await self._outbox.add(session, ProjectionDrift(day=day, accounts=len(accounts)))


def expected_numbers(
    accounts: Mapping[UUID, AccountFacts],
    orders: Sequence[OrderSnapshot],
    sales: Mapping[UUID, StoreSalesTotals],
) -> dict[UUID, Expected]:
    """The day's numbers of each account by the rules a rebuild writes its rows with.

    A store's row holds what it bought and its own sales, a supplier's what it sold. An order
    a store sent to itself is in neither, and a store that sold to another store has no row
    for it: counting either here reported the same healthy day as a drift every night.
    """
    stores = {key for key, facts in accounts.items() if facts.kind is AccountKind.STORE}
    suppliers = {key for key, facts in accounts.items() if facts.kind is AccountKind.SUPPLIER}
    expected: defaultdict[UUID, Expected] = defaultdict(Expected)
    for order in orders:
        if order.status == "cancelled" or order.to_itself:
            continue
        if order.store_org_id in stores and not order.store_deleted:
            store = expected[order.store_org_id]
            expected[order.store_org_id] = replace(
                store, orders=store.orders + 1, purchases=store.purchases + order.amount
            )
        if order.supplier_org_id in suppliers and not order.supplier_deleted:
            supplier = expected[order.supplier_org_id]
            expected[order.supplier_org_id] = replace(
                supplier, orders=supplier.orders + 1, revenue=supplier.revenue + order.amount
            )
    for account in stores & sales.keys():
        expected[account] = replace(expected[account], revenue=sales[account].revenue)
    return dict(expected)


def _mismatches(
    accounts: Mapping[UUID, AccountFacts],
    rows: Mapping[UUID, AccountDaily],
    expected: Mapping[UUID, Expected],
) -> list[UUID]:
    found: list[UUID] = []
    for account in set(rows) | set(expected):
        account_facts = accounts.get(account)
        if account_facts is None:
            continue
        want = expected.get(account, Expected())
        row = rows.get(account)
        if row is None:
            if want.orders or want.purchases or want.revenue:
                found.append(account)
            continue
        if row.orders != want.orders:
            found.append(account)
            continue
        if account_facts.kind is AccountKind.STORE:
            if not _close(row.purchases, want.purchases) or not _close(row.revenue, want.revenue):
                found.append(account)
        elif not _close(row.revenue, want.revenue):
            found.append(account)
    return found


def _close(left: Decimal, right: Decimal) -> bool:
    return abs(left - right) <= TOLERANCE


async def _state(session: AsyncSession, state: str, day: date, detail: dict[str, Any]) -> None:
    statement = insert(ProjectionState).values(
        name=STATE_NAME,
        cursor=day.isoformat(),
        state=state,
        detail=detail,
        updated_at=datetime.now(UTC),
    )
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=[ProjectionState.name],
            set_={
                "cursor": day.isoformat(),
                "state": state,
                "detail": detail,
                "updated_at": datetime.now(UTC),
            },
        )
    )
