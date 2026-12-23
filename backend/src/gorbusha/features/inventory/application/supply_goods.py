"""The market's goods as a store decides about them: every supplier's offer of each one."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from gorbusha.core.search import search_score
from gorbusha.features.inventory.application.position_edit import Positions
from gorbusha.features.inventory.domain.markup import StoreMarkup, price_with_markup
from gorbusha.features.inventory.domain.supply import (
    NO_DECISION,
    Decision,
    Listing,
    is_broadcast,
    ranked,
)

VIEWS = frozenset({"all", "overlaps", "shown", "hidden"})


@dataclass(frozen=True, slots=True)
class SupplyOffer:
    """One supplier's price and stock of the good, beside the others'."""

    supplier_id: UUID
    supplier_name: str
    price: Decimal
    available: int
    # Поставщик, чьи единицы сейчас стоят в витрине.
    chosen: bool
    # Поставщик исключён из трансляции целиком.
    excluded: bool


@dataclass(frozen=True, slots=True)
class SupplyGood:
    """One product of the market and what the store decided about it."""

    sku: str
    name: str
    country: str
    category: str
    memory: str
    color: str
    offers: tuple[SupplyOffer, ...]
    broadcast: bool
    preferred_supplier_id: UUID | None
    markup: StoreMarkup | None
    fixed_price: Decimal | None
    retail_price: Decimal | None
    # Свои единицы магазина, с которыми товар объединён.
    own_units: int
    rows: tuple[UUID, ...] = ()

    @property
    def overlap(self) -> bool:
        """Whether several suppliers sell the identical product."""
        return len({offer.supplier_id for offer in self.offers}) > 1


@dataclass(frozen=True, slots=True)
class SupplyFilters:
    """Which goods the desk shows."""

    query: str = ""
    view: str = "all"
    supplier_id: UUID | None = None
    category: str = ""


def goods_of(positions: Positions, markup: StoreMarkup | None) -> tuple[SupplyGood, ...]:
    """Every good of the market, by name, with the store's decision and the resulting price."""
    shown = {item.supply.sku: item for item in positions.items if item.supply is not None}
    view = positions.supply.view
    goods: list[SupplyGood] = []
    for key, listings in view.listings.items():
        decision = view.decisions.get(key, NO_DECISION)
        order = ranked(listings, view.settings, decision)
        lead = order[0] if order else listings[0]
        item = shown.get(key)
        facts = None if item is None else item.supply
        active = bool(order) and is_broadcast(view.settings, decision)
        goods.append(
            SupplyGood(
                sku=key,
                name=lead.name,
                country=lead.identity.country,
                category=lead.category,
                memory=lead.memory,
                color=lead.color,
                offers=_offers(listings, order[0] if active else None, view.settings.suppliers_off),
                broadcast=active,
                preferred_supplier_id=decision.supplier_id,
                markup=decision.markup,
                fixed_price=decision.retail_price,
                retail_price=(
                    _price(lead, decision, markup) if item is None else item.retail_price
                ),
                own_units=0 if facts is None else max(0, facts.balance),
                rows=() if facts is None else facts.rows,
            )
        )
    return tuple(sorted(goods, key=lambda good: (good.name.casefold(), good.country, good.sku)))


def matching(goods: Iterable[SupplyGood], filters: SupplyFilters) -> list[SupplyGood]:
    """The goods the filters leave, in their order."""
    query = filters.query.strip()
    return [
        good
        for good in goods
        if _in_view(good, filters.view)
        and (not filters.category or good.category == filters.category)
        and (
            filters.supplier_id is None
            or any(offer.supplier_id == filters.supplier_id for offer in good.offers)
        )
        and (not query or search_score(query, [good.name, good.sku, good.country]) > 0)
    ]


def _in_view(good: SupplyGood, view: str) -> bool:
    if view == "overlaps":
        return good.overlap
    if view == "shown":
        return good.broadcast
    if view == "hidden":
        return not good.broadcast
    return True


def _offers(
    listings: Sequence[Listing], chosen: Listing | None, off: frozenset[UUID]
) -> tuple[SupplyOffer, ...]:
    return tuple(
        SupplyOffer(
            supplier_id=item.supplier_id,
            supplier_name=item.supplier_name,
            price=item.price,
            available=item.available,
            chosen=chosen is not None and item.product_id == chosen.product_id,
            excluded=item.supplier_id in off,
        )
        for item in listings
    )


def _price(lead: Listing, decision: Decision, markup: StoreMarkup | None) -> Decimal | None:
    """The price the good would have in the showcase."""
    if decision.retail_price is not None:
        return decision.retail_price
    rule = decision.markup or markup
    return None if rule is None else price_with_markup(lead.price, rule)
