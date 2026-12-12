"""Spend reports for the operator's screens: the database, USD and RUB (§3.6, F6-D5).

Application services, not routes: `studio`'s AI models screen and `identity`'s account card
call them from their own admin routers. Every report reads `provider_costs`
and adds them up; rubles are the sum of each row's own rubles, at the rate of its moment,
and the rows written without a rate are counted apart. Days, weeks and months are the
business calendar's (ADR 0058), like the counters'.
"""

from calendar import monthrange
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from typing import Any, Final
from uuid import UUID

from sqlalchemy import Select, func, select

from gorbusha.core.ai.costs.records import ProviderCost
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.business_calendar import BusinessCalendar
from gorbusha.core.kernel.tenancy import TenancyScope

ZERO: Final = Decimal(0)
CENTS: Final = Decimal("0.01")
SHORTEST_ELAPSED: Final = timedelta(hours=1)
PACE_DAYS: Final = 7


class SummaryGroup(StrEnum):
    """What a summary is grouped by."""

    PROVIDER = "provider"
    MODEL = "model"
    FEATURE = "feature"


class ReportPeriod(StrEnum):
    """Which rows a summary adds up."""

    TODAY = "today"
    MONTH = "month"
    ALL_TIME = "all_time"


@dataclass(frozen=True, slots=True)
class SummaryRow:
    """One group's calls and money; `without_rate` rows have USD but no rubles."""

    key: str
    calls: int
    cost_usd: Decimal
    cost_rub: Decimal
    without_rate: int


@dataclass(frozen=True, slots=True)
class DailyRow:
    """One model's day: calls, tokens and money."""

    day: date
    provider: str
    model: str
    calls: int
    input_tokens: int
    output_tokens: int
    audio_tokens: int
    cost_usd: Decimal


@dataclass(frozen=True, slots=True)
class Forecast:
    """The month so far and where it ends at the pace of the last seven full days."""

    month_to_date_usd: Decimal
    projected_usd: Decimal
    elapsed_days: Decimal
    days_in_month: int
    # Средний расход последних семи полных деловых дней: им продолжается месяц.
    daily_pace_usd: Decimal = ZERO


@dataclass(frozen=True, slots=True)
class MonthTotals:
    """The month's calls and tokens across every model, the database."""

    calls: int
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True, slots=True)
class UserSpend:
    """One person's AI spend: today, this ISO week and this month, in USD."""

    today_usd: Decimal
    week_usd: Decimal
    month_usd: Decimal


class SpendReports:
    """Reports over the cost rows, by the business calendar's periods."""

    def __init__(self, transactions: Transactions, business: BusinessCalendar) -> None:
        self._transactions = transactions
        self._business = business

    async def summary(
        self,
        group: SummaryGroup,
        period: ReportPeriod,
        at: datetime,
        *,
        without: tuple[str, ...] = (),
    ) -> tuple[SummaryRow, ...]:
        """Calls and money per provider, model or feature, the largest spend first; `without`
        leaves out the calls of these features, which a screen shows on their own line."""
        column = getattr(ProviderCost, group.value)
        statement = select(
            column, func.count(), func.sum(ProviderCost.cost_usd),
            func.sum(ProviderCost.cost_rub), func.count() - func.count(ProviderCost.cost_rub),
        ).group_by(column)  # fmt: skip
        if without:
            statement = statement.where(ProviderCost.feature.not_in(without))
        if period is ReportPeriod.TODAY:
            statement = statement.where(ProviderCost.created_at >= self._business.day_window(at)[0])
        elif period is ReportPeriod.MONTH:
            month, _ = self._business.month_window(at)
            statement = statement.where(ProviderCost.created_at >= month)
        totals: dict[str, list[Any]] = {}
        for key, calls, usd, rub, unrated in await self._both(statement):
            row = totals.setdefault(str(key), [0, ZERO, ZERO, 0])
            row[0] += calls
            row[1] += usd or ZERO
            row[2] += rub or ZERO
            row[3] += unrated
        rows = [SummaryRow(key, *values) for key, values in totals.items()]
        return tuple(sorted(rows, key=lambda row: row.cost_usd, reverse=True))

    def days(self, at: datetime, days: int = 30) -> tuple[date, ...]:
        """The business dates `daily` covers, oldest first, today included."""
        today = self._business.date_of(at)
        return tuple(today - timedelta(days=back) for back in range(days - 1, -1, -1))

    async def daily(self, at: datetime, days: int = 30) -> tuple[DailyRow, ...]:
        """Each model's days over the last `days`, oldest first; a day without calls has no row."""
        # Сутки делового пояса, как у счётчиков, а не по часовому поясу сеанса базы.
        zone = self._business.zone
        day = func.date_trunc("day", ProviderCost.created_at, self._business.zone_name)
        first = self._business.midnight(self.days(at, days)[0])
        statement = (
            select(
                day,
                ProviderCost.provider,
                ProviderCost.model,
                func.count(),
                func.sum(ProviderCost.input_tokens),
                func.sum(ProviderCost.output_tokens),
                func.sum(ProviderCost.input_audio_tokens + ProviderCost.output_audio_tokens),
                func.sum(ProviderCost.cost_usd),
            )
            .where(ProviderCost.created_at >= first)
            .group_by(day, ProviderCost.provider, ProviderCost.model)
        )
        totals: dict[tuple[date, str, str], list[Any]] = {}
        for moment, provider, model, *numbers in await self._both(statement):
            key = (moment.astimezone(zone).date(), provider, model)
            row = totals.setdefault(key, [0, 0, 0, 0, ZERO])
            for index, number in enumerate(numbers):
                row[index] += number or 0
        return tuple(DailyRow(*key, *values) for key, values in sorted(totals.items()))

    async def forecast(self, at: datetime) -> Forecast:
        """The month to date, then each day after today at the mean of the last seven full
        business days — a pace that follows a change within a week, where the month's own
        pace over its first days would swing."""
        start, _ = self._business.month_window(at)
        today = self._business.date_of(at)
        week = self._business.midnight(today - timedelta(days=PACE_DAYS))
        midnight = self._business.midnight(today)
        usd = ProviderCost.cost_usd
        statement = select(
            func.sum(usd).filter(ProviderCost.created_at >= start),
            func.sum(usd).filter(
                ProviderCost.created_at >= week, ProviderCost.created_at < midnight
            ),
        ).where(ProviderCost.created_at >= min(start, week))
        rows = await self._both(statement)
        so_far = sum((month or ZERO for month, _ in rows), ZERO)
        pace = sum((days or ZERO for _, days in rows), ZERO) / PACE_DAYS
        elapsed = max(at - start, SHORTEST_ELAPSED)
        elapsed_days = Decimal(elapsed.total_seconds()) / Decimal(86_400)
        length = monthrange(start.year, start.month)[1]
        projected = (so_far + pace * (length - today.day)).quantize(CENTS)
        return Forecast(
            so_far, projected, elapsed_days.quantize(Decimal("0.001")), length, pace.quantize(CENTS)
        )

    async def month_totals(self, at: datetime) -> MonthTotals:
        """The business month's calls and text tokens so far."""
        start, _ = self._business.month_window(at)
        statement = select(
            func.count(), func.sum(ProviderCost.input_tokens), func.sum(ProviderCost.output_tokens)
        ).where(ProviderCost.created_at >= start)
        totals = [0, 0, 0]
        for row in await self._both(statement):
            for index, number in enumerate(row):
                totals[index] += number or 0
        return MonthTotals(*totals)

    async def user_spend(self, user_id: UUID, at: datetime) -> UserSpend:
        """One person's spend from's rows."""
        today, _ = self._business.day_window(at)
        week, _ = self._business.week_window(at)
        month, _ = self._business.month_window(at)
        usd = ProviderCost.cost_usd
        statement = select(
            func.sum(usd).filter(ProviderCost.created_at >= today),
            func.sum(usd).filter(ProviderCost.created_at >= week),
            func.sum(usd).filter(ProviderCost.created_at >= month),
        ).where(ProviderCost.user_id == user_id, ProviderCost.created_at >= min(week, month))
        async with self._transactions.begin(TenancyScope(), read_only=True) as session:
            row = (await session.execute(statement)).one()
        return UserSpend(*(value or ZERO for value in row))

    async def _both(self, statement: Select[*tuple[Any, ...]]) -> Sequence[Any]:
        """The statement's rows from the database."""
        rows: list[Any] = []
        async with self._transactions.begin(TenancyScope(), read_only=True) as session:
            rows += (await session.execute(statement)).all()
        return rows
