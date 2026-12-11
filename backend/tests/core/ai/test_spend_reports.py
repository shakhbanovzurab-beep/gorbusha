"""Spend reports sum the database; the rebuild restores the counters from the cost rows."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

import httpx
from redis.asyncio import Redis

from gorbusha.core.ai.adapters.openrouter import OPENROUTER_API
from gorbusha.core.ai.calls import PlatformAccount
from gorbusha.core.ai.costs.entries import CostEntry
from gorbusha.core.ai.spend.guard import Ceilings
from gorbusha.core.ai.spend.kill_switch import KillSwitch
from gorbusha.core.ai.spend.reports import ReportPeriod, SpendReports, SummaryGroup
from gorbusha.core.ai.spend.standing import OpenRouterCredits, SpendStanding
from gorbusha.core.kernel.ids import new_id
from tests.core.ai.bench import ORG_ID, USER_ID, Doubles, ai_bench
from tests.doubles.business_calendar import MOSCOW
from tests.harness.database_access import DatabaseAccess

OTHER_USER = UUID("0190f0f0-0000-7000-8000-0000000000a2")
# Следующий московский месяц: его начало — 21:00 UTC последнего дня текущего месяца UTC, так что
# пограничная строка ложится в существующую партицию, а не в прошедший месяц без партиции.
BASE, _ = MOSCOW.month_window(MOSCOW.month_window(datetime.now(UTC))[1])
AT = BASE + timedelta(days=2, hours=2)


def row(at: datetime, cost: str, *, model: str = "probe/chat", **fields: object) -> CostEntry:
    """A recorded call of a user in."""
    values: dict[str, object] = {
        "user_id": USER_ID, "org_id": ORG_ID, "cost_id": new_id(),
        "created_at": at, "effect_key": f"report:{new_id().hex}", "provider": "openrouter",
        "model": model, "kind": "chat", "feature": "probe.chat", "call_class": "standard",
        "origin": "interactive", "outcome": "ok", "input_tokens": 100, "output_tokens": 10,
        "cost_usd": Decimal(cost), "cost_source": "reported",
        "exchange_rate_used": Decimal("90.0000"), "cost_rub": Decimal(cost) * 90,
    }  # fmt: skip
    values.update(fields)
    return CostEntry.model_validate(values)


async def seeded(db: DatabaseAccess) -> SpendReports:
    """Rows: two today, one earlier this month, one without a rate."""
    writer = ai_bench(db.transactions).writer
    for entry in (
        row(AT - timedelta(hours=1), "0.30"),
        row(AT - timedelta(minutes=5), "0.20", model="probe/other", feature="leo.turn"),
        row(BASE + timedelta(hours=1), "0.50"),
        row(AT - timedelta(hours=1), "0.10", user_id=OTHER_USER,
            exchange_rate_used=None, cost_rub=None),
    ):  # fmt: skip
        await writer.write(entry)
    return SpendReports(db.transactions, MOSCOW)


async def test_a_summary_adds_up_the_rows(db: DatabaseAccess) -> None:
    reports = await seeded(db)

    today = await reports.summary(SummaryGroup.PROVIDER, ReportPeriod.TODAY, AT)
    month = await reports.summary(SummaryGroup.MODEL, ReportPeriod.MONTH, AT)
    features = await reports.summary(SummaryGroup.FEATURE, ReportPeriod.ALL_TIME, AT)

    [provider] = today
    assert (provider.key, provider.calls, provider.cost_usd) == ("openrouter", 3, Decimal("0.60"))
    assert (provider.cost_rub, provider.without_rate) == (Decimal("45.00"), 1)
    assert [(r.key, r.cost_usd) for r in month] == [
        ("probe/chat", Decimal("0.90")), ("probe/other", Decimal("0.20")),
    ]  # fmt: skip
    assert {r.key: r.calls for r in features} == {"probe.chat": 3, "leo.turn": 1}


async def test_a_daily_series_carries_each_model_s_tokens(db: DatabaseAccess) -> None:
    reports = await seeded(db)

    series = await reports.daily(AT, days=3)
    covered = reports.days(AT, days=3)

    by_day = {(r.day, r.model): (r.calls, r.input_tokens, r.cost_usd) for r in series}
    assert by_day[(AT.date(), "probe/chat")] == (2, 200, Decimal("0.40"))
    assert by_day[(AT.date(), "probe/other")] == (1, 100, Decimal("0.20"))
    # 01:00 по Москве первого числа — ещё 22:00 UTC последнего дня прошлого месяца: день и месяц
    # строки — московские (ADR 0058).
    assert (BASE + timedelta(hours=1)).astimezone(UTC).day != 1
    assert by_day[(BASE.date(), "probe/chat")] == (1, 100, Decimal("0.50"))
    assert covered == tuple(AT.date() - timedelta(days=back) for back in (2, 1, 0))


async def test_the_forecast_runs_the_rest_of_the_month_at_the_last_seven_days_pace(
    db: DatabaseAccess,
) -> None:
    reports = await seeded(db)

    forecast = await reports.forecast(AT)

    # Полные дни — с 1-го по 2-е число и пять дней прошлого месяца; сегодня, 3-е, не в счёт.
    pace = Decimal("0.50") / 7
    days_after_today = forecast.days_in_month - 3
    assert forecast.month_to_date_usd == Decimal("1.10")
    assert forecast.daily_pace_usd == pace.quantize(Decimal("0.01"))
    assert forecast.projected_usd == (Decimal("1.10") + pace * days_after_today).quantize(
        Decimal("0.01")
    )


async def test_one_person_s_spend_sums_their_rows(db: DatabaseAccess) -> None:
    reports = await seeded(db)

    spend = await reports.user_spend(USER_ID, AT)

    assert (spend.today_usd, spend.month_usd) == (Decimal("0.50"), Decimal("1.00"))
    assert spend.today_usd <= spend.week_usd <= spend.month_usd


async def test_the_openrouter_balance_is_read_once_in_five_minutes() -> None:
    asked: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        asked.append(request.headers["Authorization"])
        return httpx.Response(200, json={"data": {"total_credits": 100.5, "total_usage": 25.75}})

    client = httpx.AsyncClient(
        base_url=OPENROUTER_API + "/",
        headers={"Authorization": "Bearer management"},
        transport=httpx.MockTransport(handle),
    )
    credits = OpenRouterCredits(client)

    first = await credits.credits()
    second = await credits.credits()

    assert first == second
    assert first is not None
    assert first.left_usd == Decimal("74.75")
    assert asked == ["Bearer management"]
    assert await OpenRouterCredits(None).credits() is None


async def test_the_standing_shows_spent_and_reserved_against_each_ceiling(
    db: DatabaseAccess, valkey: Redis
) -> None:
    writer = ai_bench(db.transactions, doubles=Doubles(valkey=valkey)).writer
    now = datetime.now(UTC)
    await writer.write(row(now, "0.25"))
    await writer.write(row(now, "0.05", user_id=None, org_id=None, platform_account="landing_demo"))
    ceilings = Ceilings(
        global_hour=400_000_000, global_day=4_000_000_000,
        platform={account.value: (5_000_000, 20_000_000) for account in PlatformAccount},
    )  # fmt: skip
    switch = KillSwitch(valkey, forced=False)
    standing = await SpendStanding(valkey, ceilings, switch, MOSCOW).standing(now)

    states = {state.name: state for state in standing.ceilings}
    assert (states["global_day"].spent_usd, states["global_day"].ceiling_usd) == (
        Decimal("0.3"), Decimal(4000),
    )  # fmt: skip
    assert states["landing_demo_hour"].spent_usd == Decimal("0.05")
    assert states["help_assistant_day"].spent_usd == Decimal(0)
    assert standing.kill_switch.engaged is False
