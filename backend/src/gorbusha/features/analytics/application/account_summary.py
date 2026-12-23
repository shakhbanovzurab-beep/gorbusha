"""The headline numbers of one account over a period and the equal one before it (Leo's
`analytics.summary`).

Both windows are summed by the database from the reconciled daily projection, so the answer
is the dashboards' own figures; a store's money it earned and money it spent stay apart. The
state of today — orders by status, open baskets, the catalogue — is the latest day's.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Final, Literal
from uuid import UUID

from sqlalchemy import Numeric, cast, func, select

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.business_calendar import BusinessCalendar
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.analytics.domain.windows import (
    StorePeriod,
    SupplierPeriod,
    Window,
    store_window,
    supplier_window,
)
from gorbusha.features.analytics.infrastructure.records import AccountDaily
from gorbusha.features.workspaces.contracts import AccountKind

type SummaryPeriod = Literal["day", "week", "month", "quarter", "year"]

DAY = AccountDaily
SUMMED: Final = ("revenue", "margin", "purchases", "orders", "sales")
STORE_PERIODS: Final[Mapping[SummaryPeriod, StorePeriod]] = {
    "day": StorePeriod.DAY,
    "week": StorePeriod.WEEK,
    "month": StorePeriod.MONTH,
    "quarter": StorePeriod.QUARTER,
    "year": StorePeriod.YEAR,
}
# Год поставщика — двенадцать календарных месяцев, как на его дашборде; квартала там нет,
# поэтому он считается теми же 90 днями, что у магазина.
SUPPLIER_PERIODS: Final[Mapping[SummaryPeriod, SupplierPeriod]] = {
    "day": SupplierPeriod.DAY,
    "week": SupplierPeriod.WEEK,
    "month": SupplierPeriod.MONTH,
    "year": SupplierPeriod.YEAR,
}


@dataclass(frozen=True, slots=True)
class Compared:
    """One figure over the window and over the window before it."""

    value: Decimal
    previous: Decimal

    @property
    def delta_percent(self) -> float | None:
        """The change in percent, or None when there was nothing to compare with."""
        if self.previous == 0:
            return None
        return float(round((self.value - self.previous) / abs(self.previous) * 100, 1))

    def over(self, count: Compared) -> Compared:
        """This figure per one of another: an average order, an average sale."""
        return Compared(_ratio(self.value, count.value), _ratio(self.previous, count.previous))


@dataclass(frozen=True, slots=True)
class AccountSummary:
    """The account's windows, their figures and today's state."""

    window: Window
    figures: Mapping[str, Compared]
    statuses: Mapping[str, int]
    open_drafts: int
    products: int
    out_of_stock: int


def summary_window(kind: AccountKind, period: SummaryPeriod, today: date) -> Window:
    """The window the account's own dashboard counts for the period."""
    if kind is AccountKind.SUPPLIER and period in SUPPLIER_PERIODS:
        return supplier_window(SUPPLIER_PERIODS[period], today)
    return store_window(STORE_PERIODS[period], today)


async def account_summary(
    transactions: Transactions,
    business: BusinessCalendar,
    account: tuple[UUID, AccountKind],
    period: SummaryPeriod,
) -> AccountSummary:
    """One account's figures for the period that ends today."""
    account_id, kind = account
    window = summary_window(kind, period, business.date_of(datetime.now(UTC)))
    inside = DAY.day >= window.start
    sums = [
        func.coalesce(func.sum(cast(getattr(DAY, name), Numeric)).filter(part), 0)
        for name in SUMMED
        for part in (inside, ~inside)
    ]
    async with transactions.begin(TenancyScope(org_id=account_id), read_only=True) as session:
        row = (
            await session.execute(
                select(*sums).where(
                    DAY.account_id == account_id,
                    DAY.day >= window.previous_start,
                    DAY.day <= window.end,
                )
            )
        ).one()
        latest = await session.scalar(
            select(DAY).where(DAY.account_id == account_id).order_by(DAY.day.desc()).limit(1)
        )
    values = [Decimal(value) for value in row]
    return AccountSummary(
        window=window,
        figures={
            name: Compared(values[2 * place], values[2 * place + 1])
            for place, name in enumerate(SUMMED)
        },
        statuses={} if latest is None else dict(latest.status_counts),
        open_drafts=0 if latest is None else latest.draft_orders,
        products=0 if latest is None else latest.catalog_products,
        out_of_stock=0 if latest is None else latest.out_of_stock,
    )


def _ratio(total: Decimal, count: Decimal) -> Decimal:
    return Decimal() if count == 0 else (total / count).quantize(Decimal("0.01"))
