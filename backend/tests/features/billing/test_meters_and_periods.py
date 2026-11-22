"""Usage windows, token routes, promo codes and money periods (BL-D3, BL-D4, BL-D7, BL-D8)."""

import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from gorbusha.features.billing.domain.meters import (
    MinutesLeft,
    TokenAllowance,
    TokenRoute,
    token_route,
    tombstones_since,
)
from gorbusha.features.billing.domain.money import Currency, Money
from gorbusha.features.billing.domain.periods import (
    Period,
    prorated,
    renewal_period_key,
    unused_refund,
)
from gorbusha.features.billing.domain.plans import BillingPeriod, ModelTier
from gorbusha.features.billing.domain.promos import (
    PromoCode,
    PromoRefusal,
    PromoRule,
    PromoRuleError,
    PromoStatus,
    Purchase,
    discounted,
)
from tests.doubles.business_calendar import MOSCOW

START = datetime(2026, 10, 1, tzinfo=UTC)
PROFESSIONAL = uuid.UUID("0199f2a0-0000-7000-8000-0000000000aa")
moments = st.integers(0, 2 * 365 * 24 * 60).map(lambda minutes: START + timedelta(minutes=minutes))


@given(now=moments)
def test_a_tombstone_still_counts_from_the_previous_business_month_s_first_moment(
    now: datetime,
) -> None:
    month, _ = MOSCOW.month_window(now)

    since = tombstones_since(now, MOSCOW)

    assert since < month
    assert MOSCOW.month_window(since)[0] == since
    assert MOSCOW.month_window(since)[1] == month


def test_minutes_are_judged_on_raw_seconds_and_uploads_are_checked_before_processing() -> None:
    left = MinutesLeft(limit_minutes=120, used_seconds=119 * 60 + 30)

    assert not left.exhausted
    assert left.remaining_minutes == 0
    assert left.covers(30)
    assert not left.covers(31)
    assert MinutesLeft(120, 120 * 60).exhausted
    assert MinutesLeft(None, 10**9).covers(10**9)


@pytest.mark.parametrize(
    ("allowance", "route"),
    [
        (TokenAllowance(ModelTier.FRONTIER, 100, 99), TokenRoute.WITHIN_ALLOWANCE),
        (TokenAllowance(ModelTier.FRONTIER, 100, 100, packs_left=5), TokenRoute.FROM_PACKS),
        (TokenAllowance(ModelTier.FRONTIER, 100, 100), TokenRoute.FALL_BACK),
        (TokenAllowance(ModelTier.FRONTIER, 0, 0), TokenRoute.FALL_BACK),
        (
            TokenAllowance(ModelTier.STANDARD, None, 10**9, daily_limit=50, used_today=49),
            TokenRoute.WITHIN_ALLOWANCE,
        ),
        (
            TokenAllowance(ModelTier.STANDARD, None, 0, daily_limit=50, used_today=50),
            TokenRoute.STOP,
        ),
    ],
)
def test_frontier_falls_back_after_packs_and_standard_stops_at_its_daily_limit(
    allowance: TokenAllowance, route: TokenRoute
) -> None:
    assert token_route(allowance) is route


@given(first=st.tuples(st.uuids(), moments), second=st.tuples(st.uuids(), moments))
def test_a_renewal_key_is_unique_per_subscription_and_date(
    first: tuple[uuid.UUID, datetime], second: tuple[uuid.UUID, datetime]
) -> None:
    same = first[0] == second[0] and first[1].date() == second[1].date()

    assert (renewal_period_key(*first) == renewal_period_key(*second)) is same


@given(
    price=st.integers(0, 10**7),
    units=st.integers(0, 50),
    days=st.integers(1, 366),
    offset_hours=st.integers(-48, 24 * 400),
)
def test_proration_and_refunds_never_exceed_the_period_s_price(
    price: int, units: int, days: int, offset_hours: int
) -> None:
    period = Period(START, START + timedelta(days=days))
    now = START + timedelta(hours=offset_hours)
    seat = Money(Currency.RUB, price)

    assert prorated(seat, units, period, now).minor <= price * units
    assert unused_refund(seat, period, now).minor <= price
    if now >= period.end:
        assert unused_refund(seat, period, now).minor == 0


def test_a_promo_code_s_status_and_its_discount() -> None:
    today = date(2026, 10, 17)
    purchase = Purchase(
        Money(Currency.RUB, 149_000),
        PROFESSIONAL,
        BillingPeriod.MONTH,
        first_payment=True,
        used_by_person=0,
        today=today,
    )
    fixed = PromoCode(
        "AUTUMN", amounts_off={Currency.RUB: 50_000}, plan_ids=frozenset({PROFESSIONAL})
    )

    assert discounted(PromoCode("HALF", percent_off=50), purchase) == Money(Currency.RUB, 74_500)
    assert discounted(fixed, purchase) == Money(Currency.RUB, 99_000)
    usd = Purchase(
        Money(Currency.USD, 1_500),
        PROFESSIONAL,
        BillingPeriod.MONTH,
        first_payment=True,
        used_by_person=0,
        today=today,
    )
    assert discounted(fixed, usd) is PromoRefusal.NOT_FOR_CURRENCY
    assert (
        PromoCode("SOON", percent_off=10, valid_from=date(2026, 11, 1)).status(today)
        is PromoStatus.SCHEDULED
    )
    assert (
        PromoCode("OLD", percent_off=10, valid_until=date(2026, 10, 1)).status(today)
        is PromoStatus.EXPIRED
    )
    assert (
        PromoCode("GONE", percent_off=10, max_redemptions=3, redemptions=3).status(today)
        is PromoStatus.EXHAUSTED
    )
    once = PromoCode("ONCE", percent_off=10, per_user_limit=1)
    again = Purchase(
        purchase.price,
        PROFESSIONAL,
        BillingPeriod.MONTH,
        first_payment=True,
        used_by_person=1,
        today=today,
    )
    assert discounted(once, again) is PromoRefusal.USED_UP_BY_PERSON


def test_a_promo_status_follows_the_cabinet_s_order() -> None:
    today = date(2026, 10, 17)
    used_up_before_it_starts = PromoCode(
        "LATER", percent_off=10, valid_from=date(2026, 11, 1), max_redemptions=1, redemptions=1
    )
    off = PromoCode("OFF", percent_off=10, valid_until=date(2026, 10, 1), active=False)

    assert used_up_before_it_starts.status(today) is PromoStatus.EXHAUSTED
    assert off.status(today) is PromoStatus.DISABLED


@pytest.mark.parametrize(
    ("build", "rule"),
    [
        (
            lambda: PromoCode("CODE", percent_off=10, amounts_off={Currency.RUB: 100}),
            PromoRule.DISCOUNT,
        ),
        (lambda: PromoCode("CODE", percent_off=101), PromoRule.PERCENT),
        (lambda: PromoCode("CODE", amounts_off={Currency.USD: 99}), PromoRule.AMOUNT),
        (
            lambda: PromoCode("CODE", percent_off=5, max_redemptions=2, per_user_limit=3),
            PromoRule.LIMITS,
        ),
        (
            lambda: PromoCode(
                "CODE", percent_off=5, valid_from=date(2026, 2, 1), valid_until=date(2026, 1, 1)
            ),
            PromoRule.DATES,
        ),
        (lambda: PromoCode("CODE", percent_off=5, plan_ids=frozenset()), PromoRule.PLANS),
        (lambda: PromoCode("lower", percent_off=5), PromoRule.CODE),
    ],
)
def test_a_promo_code_names_the_rule_it_breaks(
    build: Callable[[], PromoCode], rule: PromoRule
) -> None:
    with pytest.raises(PromoRuleError) as refused:
        build()

    assert refused.value.code == rule.value


def test_a_code_left_without_plans_may_exist_switched_off() -> None:
    assert (
        PromoCode("ORPHAN", percent_off=5, plan_ids=frozenset(), active=False).status(
            date(2026, 10, 17)
        )
        is PromoStatus.DISABLED
    )
