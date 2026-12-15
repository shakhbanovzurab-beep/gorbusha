"""The cheapest way to buy a list of goods across suppliers (ADR 0098 LO-D7).

Each wanted line names a quantity and the listings that are that very product — a listing
belongs to one line, so lines of the same product are merged before planning; each supplier
may set a minimum order. The plan first buys as many of the wanted units as stock allows,
then pays as little as possible, then splits over as few suppliers as possible.

Every set of suppliers is tried (the market has a handful, at most `SUPPLIERS_MAX` are
weighed). Within one set, filling each line from its cheapest listings is optimal; it is
accepted when every supplier of the set reaches its minimum. When it does not, units are
moved to the supplier short of its minimum at the least extra cost — a sound choice, but not
always the cheapest one. The plan therefore carries a certificate: `exact` holds when no set
that needed such a move could have done better, because filling it without minimums — a lower
bound of what it can cost — is already no better than the plan.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from itertools import combinations
from typing import Final
from uuid import UUID

SUPPLIERS_MAX: Final = 10
# Переносов к недобравшим минимум не больше этого: каждый переносит сразу сколько нужно.
MOVES_MAX: Final = 200
ZERO: Final = Decimal(0)


@dataclass(frozen=True, slots=True)
class Offer:
    """One supplier's listing a line may take units from."""

    supplier: UUID
    product: UUID
    price: Decimal
    # Сколько можно взять; None — поставщик остатка не ведёт.
    available: int | None


@dataclass(frozen=True, slots=True)
class Wanted:
    """One wanted line: how many units, and the listings that are that product."""

    quantity: int
    offers: tuple[Offer, ...]


@dataclass(frozen=True, slots=True)
class Take:
    """Units of one line bought from one listing."""

    line: int
    offer: Offer
    quantity: int

    @property
    def cost(self) -> Decimal:
        return self.offer.price * self.quantity


@dataclass(frozen=True, slots=True)
class Plan:
    """What to buy where, what no supplier has, the total, and whether it is proven cheapest."""

    takes: tuple[Take, ...]
    short: tuple[int, ...]
    total: Decimal
    exact: bool
    suppliers: frozenset[UUID] = field(default_factory=frozenset)

    @property
    def rank(self) -> tuple[int, Decimal, int]:
        return (sum(self.short), self.total, len(self.suppliers))


def plan_purchase(wanted: Sequence[Wanted], minimums: Mapping[UUID, Decimal]) -> Plan:
    """The best plan over every set of the cheapest `SUPPLIERS_MAX` suppliers that can reach
    their minimum at all."""
    suppliers = [s for s in _weighed(wanted) if _ceiling(wanted, s) >= minimums.get(s, ZERO)]
    best: Plan | None = None
    doubtful: list[tuple[int, Decimal, int]] = []
    for size in range(1, len(suppliers) + 1):
        for chosen in combinations(suppliers, size):
            filled = _fill(wanted, frozenset(chosen))
            if filled.suppliers != frozenset(chosen):
                continue
            plan = filled if _meets(filled, minimums) else _repair(wanted, filled, minimums)
            if plan is not filled:
                doubtful.append(filled.rank)
            if plan is not None and (best is None or plan.rank < best.rank):
                best = plan
    if best is None:
        return Plan((), tuple(line.quantity for line in wanted), ZERO, exact=not doubtful)
    proven = all(bound >= best.rank for bound in doubtful)
    return Plan(best.takes, best.short, best.total, proven, best.suppliers)


def single_supplier(wanted: Sequence[Wanted], minimums: Mapping[UUID, Decimal]) -> Plan | None:
    """The cheapest plan that buys everything from one supplier, if any can."""
    plans = [
        filled
        for supplier in _weighed(wanted)
        if not sum((filled := _fill(wanted, frozenset({supplier}))).short)
        and _meets(filled, minimums)
    ]
    return min(plans, key=lambda plan: plan.total, default=None)


def _weighed(wanted: Sequence[Wanted]) -> list[UUID]:
    """The suppliers with offers, cheapest first, at most `SUPPLIERS_MAX`."""
    cheapest: dict[UUID, Decimal] = {}
    for line in wanted:
        for offer in line.offers:
            cheapest[offer.supplier] = min(cheapest.get(offer.supplier, offer.price), offer.price)
    ordered = sorted(cheapest, key=lambda supplier: (cheapest[supplier], str(supplier)))
    return ordered[:SUPPLIERS_MAX]


def _ceiling(wanted: Sequence[Wanted], supplier: UUID) -> Decimal:
    """The most the supplier could be paid: every wanted unit at its dearest listing there.
    A supplier whose minimum is above it can be in no plan."""
    total = ZERO
    for line in wanted:
        prices = [offer.price for offer in line.offers if offer.supplier == supplier]
        total += max(prices, default=ZERO) * line.quantity
    return total


def _fill(wanted: Sequence[Wanted], chosen: frozenset[UUID]) -> Plan:
    """Each line from its cheapest listings of the chosen suppliers, as far as stock allows."""
    takes: list[Take] = []
    short: list[int] = []
    for index, line in enumerate(wanted):
        left = line.quantity
        offers = sorted(
            (offer for offer in line.offers if offer.supplier in chosen),
            key=lambda offer: (offer.price, str(offer.supplier), str(offer.product)),
        )
        for offer in offers:
            if left == 0:
                break
            units = left if offer.available is None else min(left, offer.available)
            if units > 0:
                takes.append(Take(index, offer, units))
                left -= units
        short.append(left)
    return _plan(takes, short)


def _plan(takes: Sequence[Take], short: Sequence[int], *, exact: bool = True) -> Plan:
    kept = tuple(take for take in takes if take.quantity > 0)
    total = sum((take.cost for take in kept), ZERO)
    used = frozenset(take.offer.supplier for take in kept)
    return Plan(kept, tuple(short), total, exact, used)


def _totals(takes: Sequence[Take]) -> dict[UUID, Decimal]:
    totals: dict[UUID, Decimal] = {}
    for take in takes:
        totals[take.offer.supplier] = totals.get(take.offer.supplier, ZERO) + take.cost
    return totals


def _meets(plan: Plan, minimums: Mapping[UUID, Decimal]) -> bool:
    totals = _totals(plan.takes)
    return all(totals[supplier] >= minimums.get(supplier, ZERO) for supplier in plan.suppliers)


def _repair(
    wanted: Sequence[Wanted], filled: Plan, minimums: Mapping[UUID, Decimal]
) -> Plan | None:
    """Move units to the suppliers short of their minimum at the least extra cost per rouble
    gained, never taking another below its own; None when no move is left."""
    takes = list(filled.takes)
    for _ in range(MOVES_MAX):
        totals = _totals(takes)
        lacking = [s for s in filled.suppliers if totals.get(s, ZERO) < minimums.get(s, ZERO)]
        if not lacking:
            return _plan(takes, filled.short, exact=False)
        move = _cheapest_move(wanted, takes, (lacking[0], totals), minimums)
        if move is None:
            return None
        takes = move
    return None


def _cheapest_move(
    wanted: Sequence[Wanted],
    takes: list[Take],
    target: tuple[UUID, dict[UUID, Decimal]],
    minimums: Mapping[UUID, Decimal],
) -> list[Take] | None:
    """The takes after the cheapest move of units to the supplier — as many as it lacks, as
    the donor can spare and the listing holds; None when no move is left."""
    supplier, totals = target
    found = _best_move(wanted, takes, target, minimums)
    if found is None:
        return None
    index, offer = found
    moved = takes[index]
    donor = moved.offer.supplier
    lacking = minimums.get(supplier, ZERO) - totals.get(supplier, ZERO)
    spare = int((totals[donor] - minimums.get(donor, ZERO)) // moved.offer.price)
    needed = int(-(-lacking // offer.price))
    units = max(1, min(needed, moved.quantity, spare, _room(takes, moved.line, offer)))
    return _moved(takes, index, offer, units)


def _best_move(
    wanted: Sequence[Wanted],
    takes: Sequence[Take],
    target: tuple[UUID, dict[UUID, Decimal]],
    minimums: Mapping[UUID, Decimal],
) -> tuple[int, Offer] | None:
    """The take and the supplier's listing whose swap costs least per rouble moved."""
    supplier, totals = target
    best: tuple[Decimal, int, Offer] | None = None
    for index, take in enumerate(takes):
        donor = take.offer.supplier
        if donor == supplier or totals[donor] - take.offer.price < minimums.get(donor, ZERO):
            continue
        for offer in wanted[take.line].offers:
            if offer.supplier == supplier and _room(takes, take.line, offer) > 0:
                ratio = (offer.price - take.offer.price) / offer.price
                if best is None or ratio < best[0]:
                    best = (ratio, index, offer)
    return None if best is None else (best[1], best[2])


def _moved(takes: Sequence[Take], index: int, offer: Offer, units: int) -> list[Take]:
    """The takes with `units` of one take moved to the listing."""
    moved = takes[index]
    rest = [
        *takes[:index],
        Take(moved.line, moved.offer, moved.quantity - units),
        *takes[index + 1 :],
    ]
    for position, take in enumerate(rest):
        if take.line == moved.line and take.offer == offer:
            rest[position] = Take(take.line, offer, take.quantity + units)
            return [take for take in rest if take.quantity > 0]
    return [take for take in [*rest, Take(moved.line, offer, units)] if take.quantity > 0]


def _room(takes: Sequence[Take], line: int, offer: Offer) -> int:
    """How many more units the listing holds for the line; a listing without a count, many."""
    taken = sum(take.quantity for take in takes if take.line == line and take.offer == offer)
    if offer.available is None:
        return 1_000_000
    return max(0, offer.available - taken)
