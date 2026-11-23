"""Comparing a projected day with its source and repairing a drift (G6.5)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.business_calendar import BusinessCalendar
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.analytics.application.projection import AnalyticsProjector
from gorbusha.features.analytics.contracts import ProjectionDrift
from gorbusha.features.analytics.infrastructure.metrics import AnalyticsMetrics
from gorbusha.features.analytics.infrastructure.records import AccountDaily, ProjectionState
from gorbusha.features.orders.contracts.analytics import ORDERS_ANALYTICS
from gorbusha.features.sales.contracts.analytics import SALES_ANALYTICS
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
class _Expected:
    """The source's numbers for one account's day."""

    orders: int = 0
    purchases: Decimal = Decimal()
    revenue: Decimal = Decimal()


class AnalyticsReconciler:
    """Checks each day's accounts against orders and sales, alerts and rebuilds a drift."""

    def __init__(
        self,
        transactions: HomeTransactions,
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

    async def reconcile_range(self, home: Home, days: int) -> int:
        """Check the last `days` business days; how many account-days disagreed."""
        today = self._business.date_of(datetime.now(UTC))
        drifted = 0
        for offset in range(days):
            drifted += await self._reconcile_day(home, today - timedelta(days=offset))
        if drifted == 0:
            async with self._transactions.begin(TenancyScope(home)) as session:
                await _state(session, "ok", today, {"checked_days": days})
        return drifted

    async def _reconcile_day(self, home: Home, day: date) -> int:
        accounts, rows, expected = await self._compare(home, day)
        mismatched = _mismatches(accounts, rows, expected)
        if not mismatched:
            return 0
        await self._alert(home, day, mismatched)
        await self._projector.rebuild_day(home, day)
        log.warning(
            "День аналитики расходился с источником и пересобран",
            home=home.value,
            day=day.isoformat(),
            accounts=len(mismatched),
        )
        return len(mismatched)

    async def _compare(
        self, home: Home, day: date
    ) -> tuple[dict[UUID, AccountFacts], dict[UUID, AccountDaily], dict[UUID, _Expected]]:
        start = self._business.midnight(day)
        end = self._business.midnight(day + timedelta(days=1))
        async with self._transactions.begin(
            TenancyScope(home), read_only=True, sweep=True
        ) as session:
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
        expected: dict[UUID, _Expected] = {}
        for order in orders:
            if order.status == "cancelled":
                continue
            store = expected.setdefault(order.store_org_id, _Expected())
            supplier = expected.setdefault(order.supplier_org_id, _Expected())
            expected[order.store_org_id] = _Expected(
                store.orders + 1, store.purchases + order.amount, store.revenue
            )
            expected[order.supplier_org_id] = _Expected(
                supplier.orders + 1, supplier.purchases, supplier.revenue + order.amount
            )
        for account, totals in sales.items():
            current = expected.setdefault(account, _Expected())
            expected[account] = _Expected(
                current.orders, current.purchases, current.revenue + totals.revenue
            )
        return accounts, rows, expected

    async def _alert(self, home: Home, day: date, accounts: Sequence[UUID]) -> None:
        self._metrics.drifted(home, len(accounts))
        detail = {
            "day": day.isoformat(),
            "accounts": [str(account) for account in accounts[:20]],
            "count": len(accounts),
        }
        async with self._transactions.begin(TenancyScope(home)) as session:
            await _state(session, "drift", day, detail)
            await self._outbox.add(session, ProjectionDrift(day=day, accounts=len(accounts)))


def _mismatches(
    accounts: Mapping[UUID, AccountFacts],
    rows: Mapping[UUID, AccountDaily],
    expected: Mapping[UUID, _Expected],
) -> list[UUID]:
    found: list[UUID] = []
    for account in set(rows) | set(expected):
        account_facts = accounts.get(account)
        if account_facts is None:
            continue
        want = expected.get(account, _Expected())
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
