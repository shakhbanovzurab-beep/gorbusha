"""The cheapest purchase across suppliers, checked against every possible split (ADR 0098).

On small markets every allocation can be listed, so the planner is compared with the true
optimum: a plan marked `exact` must be it, and any plan respects stock, the wanted quantities
and each supplier's minimum order.
"""

import itertools
import uuid
from collections.abc import Iterator, Mapping, Sequence
from decimal import Decimal

from hypothesis import given, settings
from hypothesis import strategies as st

from gorbusha.features.orders.domain.purchase_plan import (
    Offer,
    Plan,
    Wanted,
    plan_purchase,
    single_supplier,
)

A, B, C = (uuid.UUID(int=n) for n in (1, 2, 3))
ZERO = Decimal(0)


def offer(supplier: uuid.UUID, price: int, available: int | None = None) -> Offer:
    return Offer(supplier, uuid.uuid4(), Decimal(price), available)


def bought(plan: Plan) -> dict[uuid.UUID, Decimal]:
    totals: dict[uuid.UUID, Decimal] = {}
    for take in plan.takes:
        totals[take.offer.supplier] = totals.get(take.offer.supplier, ZERO) + take.cost
    return totals


def splits(line: Wanted) -> Iterator[tuple[int, ...]]:
    caps = [
        line.quantity if o.available is None else min(o.available, line.quantity)
        for o in line.offers
    ]
    for counts in itertools.product(*(range(cap + 1) for cap in caps)):
        if sum(counts) <= line.quantity:
            yield counts


def optimum(
    wanted: Sequence[Wanted], minimums: Mapping[uuid.UUID, Decimal]
) -> tuple[int, Decimal, int]:
    """The best (short, total, suppliers) of every allocation that meets the minimums."""
    best = (sum(line.quantity for line in wanted), ZERO, 0)
    for choice in itertools.product(*(list(splits(line)) for line in wanted)):
        totals: dict[uuid.UUID, Decimal] = {}
        short = 0
        for line, counts in zip(wanted, choice, strict=True):
            short += line.quantity - sum(counts)
            for item, count in zip(line.offers, counts, strict=True):
                if count:
                    totals[item.supplier] = totals.get(item.supplier, ZERO) + item.price * count
        if any(total < minimums.get(s, ZERO) for s, total in totals.items()):
            continue
        rank = (short, sum(totals.values(), ZERO), len(totals))
        best = min(best, rank)
    return best


def test_each_line_is_bought_where_it_is_cheapest_across_suppliers() -> None:
    phones = Wanted(10, (offer(A, 100, 6), offer(B, 105, 20), offer(C, 120)))
    laptops = Wanted(3, (offer(A, 900), offer(B, 850, 2), offer(C, 870)))

    plan = plan_purchase([phones, laptops], {})

    assert [(t.line, t.offer.supplier, t.quantity) for t in plan.takes] == [
        (0, A, 6), (0, B, 4), (1, B, 2), (1, C, 1),
    ]  # fmt: skip
    assert plan.total == Decimal(600 + 420 + 1700 + 870)
    assert plan.short == (0, 0)
    assert plan.exact


def test_a_supplier_s_minimum_order_is_met_or_the_supplier_is_left_out() -> None:
    phones = Wanted(2, (offer(A, 100), offer(B, 101)))

    plan = plan_purchase([phones], {A: Decimal(1000)})

    assert {t.offer.supplier for t in plan.takes} == {B}
    assert plan.total == Decimal(202)
    assert plan.exact


def test_what_no_supplier_holds_is_short_and_the_rest_is_bought() -> None:
    plan = plan_purchase([Wanted(5, (offer(A, 10, 2), offer(B, 12, 1)))], {})

    assert plan.short == (2,)
    assert plan.total == Decimal(32)


def test_a_single_supplier_plan_is_the_cheapest_one_that_holds_everything() -> None:
    wanted = [Wanted(2, (offer(A, 100), offer(B, 90, 1))), Wanted(1, (offer(A, 50), offer(B, 70)))]

    single = single_supplier(wanted, {})

    assert single is not None
    assert {t.offer.supplier for t in single.takes} == {A}
    assert single.total == Decimal(250)


market = st.lists(
    st.tuples(
        st.integers(1, 3),
        st.lists(
            st.tuples(
                st.sampled_from([A, B, C]),
                st.integers(1, 9),
                st.one_of(st.none(), st.integers(0, 3)),
            ),
            min_size=1,
            max_size=3,
        ),
    ),
    min_size=1,
    max_size=2,
)


@settings(max_examples=150, deadline=None)
@given(market, st.dictionaries(st.sampled_from([A, B, C]), st.integers(0, 25), max_size=3))
def test_a_plan_respects_stock_and_minimums_and_an_exact_one_is_the_optimum(
    lines: list[tuple[int, list[tuple[uuid.UUID, int, int | None]]]], floors: dict[uuid.UUID, int]
) -> None:
    wanted = [
        Wanted(quantity, tuple(offer(s, p, a) for s, p, a in offers)) for quantity, offers in lines
    ]
    minimums = {supplier: Decimal(value) for supplier, value in floors.items()}

    plan = plan_purchase(wanted, minimums)

    for take in plan.takes:
        assert take.offer.available is None or take.quantity <= take.offer.available
    for index, line in enumerate(wanted):
        assert (
            sum(t.quantity for t in plan.takes if t.line == index) + plan.short[index]
            == line.quantity
        )
    assert all(total >= minimums.get(s, ZERO) for s, total in bought(plan).items())
    best = optimum(wanted, minimums)
    assert plan.rank >= best
    if plan.exact:
        assert plan.rank == best
