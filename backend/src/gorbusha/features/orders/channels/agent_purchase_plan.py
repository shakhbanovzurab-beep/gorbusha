"""Leo's `orders.plan_purchase`: a store's wanted goods, planned at the lowest total (LO-D7).

Each wanted item is found in the market by its words; its listings are grouped by the
sameness key (ADR 0097) so only the very same product is compared — a different colour or
memory is another product. Words that fit several products are not guessed: the item comes
back with its variants to choose from. Items of one product and one condition are bought as
one line; the domain planner then splits the lines over the suppliers at the lowest total
under stock and minimum orders, and says whether that total is proven the lowest.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Final
from uuid import UUID

from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.contracts.market_offers import MARKET_OFFERS, MarketOffer
from gorbusha.features.orders.channels.agent_purchase_specs import (
    ItemPlan,
    PlanLine,
    PlanPurchase,
    PurchasePlan,
    SupplierTotal,
    Variant,
    WantedItem,
)
from gorbusha.features.orders.domain.purchase_plan import (
    Offer,
    Plan,
    Wanted,
    plan_purchase,
    single_supplier,
)

OFFERS_LIMIT: Final = 400
VARIANTS_MAX: Final = 8
CENT: Final = Decimal("0.01")


@dataclass
class _Line:
    """One product under one condition, bought for one or more wanted items."""

    offers: tuple[MarketOffer, ...]
    items: list[tuple[int, int]] = field(default_factory=list)

    @property
    def quantity(self) -> int:
        return sum(quantity for _, quantity in self.items)


def _fits(offer: MarketOffer, wanted: WantedItem) -> bool:
    country = wanted.country.upper() if wanted.country else None
    return (country is None or offer.country == country) and (
        wanted.max_price is None or offer.price <= wanted.max_price
    )


def _groups(offers: Sequence[MarketOffer], wanted: WantedItem) -> dict[str, list[MarketOffer]]:
    groups: dict[str, list[MarketOffer]] = {}
    for offer in offers:
        if _fits(offer, wanted) and (wanted.product in {None, offer.sameness}):
            groups.setdefault(offer.sameness, []).append(offer)
    return groups


def _variant(product: str, offers: Sequence[MarketOffer]) -> Variant:
    cheapest = min(offers, key=lambda offer: offer.price)
    return Variant(
        product=product, name=cheapest.name, storage=cheapest.storage, color=cheapest.color,
        countries=sorted({c for offer in offers for c in offer.countries}),
        best_price=cheapest.price, suppliers=len({offer.supplier_id for offer in offers}),
    )  # fmt: skip


class PurchasePlanning:
    """Plans a store's purchase over the market's orderable listings."""

    def __init__(self, ports: PortDirectory) -> None:
        self._ports = ports

    async def plan(self, request: PlanPurchase) -> PurchasePlan:
        """The cheapest purchase of the wanted goods, with what could not be planned."""
        finder = self._ports.get(MARKET_OFFERS)
        lines: dict[tuple[str, str | None, Decimal | None], _Line] = {}
        states: dict[int, ItemPlan] = {}
        for index, wanted in enumerate(request.items):
            found = await finder.find(wanted.query, OFFERS_LIMIT)
            groups = _groups(found, wanted)
            if len(groups) == 1:
                product, offers = next(iter(groups.items()))
                key = (product, wanted.country and wanted.country.upper(), wanted.max_price)
                lines.setdefault(key, _Line(tuple(offers))).items.append((index, wanted.quantity))
                continue
            variants = sorted(
                (_variant(product, offers) for product, offers in groups.items()),
                key=lambda variant: variant.best_price,
            )[:VARIANTS_MAX]
            states[index] = ItemPlan(
                item=index, status="choose" if variants else "not_found", product=None,
                name=None, wanted=wanted.quantity, planned=0, variants=variants,
            )  # fmt: skip
        return _answer(list(lines.values()), states, len(request.items))


def _answer(lines: list[_Line], states: dict[int, ItemPlan], count: int) -> PurchasePlan:
    """The plan of the lines, with each item's outcome in request order."""
    wanted = [Wanted(line.quantity, tuple(_offer(o) for o in line.offers)) for line in lines]
    minimums = {o.supplier_id: Decimal(o.min_order) for line in lines for o in line.offers}
    plan = plan_purchase(wanted, minimums)
    listings = {(o.supplier_id, o.product_id): o for line in lines for o in line.offers}
    for position, line in enumerate(lines):
        states.update(_line_states(line, plan.short[position] if plan.short else line.quantity))
    plan_lines = _plan_lines(plan, lines, listings)
    total = plan.total.quantize(CENT)
    single_total = _single_total(wanted, minimums)
    complete = not any(plan.short)
    return PurchasePlan(
        items=[states[index] for index in range(count)],
        lines=plan_lines,
        suppliers=_suppliers(plan_lines, listings),
        total=total,
        currency=_currency(listings),
        exact=plan.exact,
        single_supplier_total=single_total,
        saving=(single_total - total) if single_total is not None and complete else None,
    )


def _plan_lines(
    plan: Plan, lines: Sequence[_Line], listings: dict[tuple[UUID, UUID], MarketOffer]
) -> list[PlanLine]:
    return [
        _plan_line(
            lines[take.line].items[0][0],
            listings[(take.offer.supplier, take.offer.product)],
            take.quantity,
        )
        for take in plan.takes
    ]


def _single_total(wanted: Sequence[Wanted], minimums: dict[UUID, Decimal]) -> Decimal | None:
    single = single_supplier(wanted, minimums) if wanted else None
    return None if single is None else single.total.quantize(CENT)


def _currency(listings: dict[tuple[UUID, UUID], MarketOffer]) -> str:
    return next(iter(listings.values())).currency if listings else "RUB"


def _offer(offer: MarketOffer) -> Offer:
    return Offer(offer.supplier_id, offer.product_id, offer.price, offer.available)


def _line_states(line: _Line, short: int) -> dict[int, ItemPlan]:
    """The line's planned units handed to its items in request order."""
    left = line.quantity - short
    name = min(line.offers, key=lambda offer: offer.price).name
    states: dict[int, ItemPlan] = {}
    for index, quantity in line.items:
        planned = min(quantity, left)
        left -= planned
        states[index] = ItemPlan(
            item=index, status="planned" if planned == quantity else "short",
            product=line.offers[0].sameness, name=name, wanted=quantity, planned=planned,
            variants=[],
        )  # fmt: skip
    return states


def _plan_line(item: int, listing: MarketOffer, quantity: int) -> PlanLine:
    return PlanLine(
        item=item, supplier_id=listing.supplier_id, supplier=listing.supplier_name,
        product_id=listing.product_id, name=listing.name, country=listing.country,
        quantity=quantity, price=listing.price, sum=(listing.price * quantity).quantize(CENT),
    )  # fmt: skip


def _suppliers(
    lines: Sequence[PlanLine], listings: dict[tuple[UUID, UUID], MarketOffer]
) -> list[SupplierTotal]:
    minimums = {supplier: offer.min_order for (supplier, _), offer in listings.items()}
    totals: dict[UUID, SupplierTotal] = {}
    for line in lines:
        known = totals.get(line.supplier_id)
        totals[line.supplier_id] = SupplierTotal(
            supplier_id=line.supplier_id, supplier=line.supplier,
            units=(known.units if known else 0) + line.quantity,
            subtotal=(known.subtotal if known else Decimal(0)) + line.sum,
            min_order=minimums[line.supplier_id],
        )  # fmt: skip
    return list(totals.values())


__all__ = ["Plan", "PurchasePlanning"]
