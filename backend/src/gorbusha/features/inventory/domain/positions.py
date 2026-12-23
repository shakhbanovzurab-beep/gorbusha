"""One showcase position per product: the store's own units and one supplier's (ADR 0125).

A supplier's stock is never written into the store's goods. Every read takes the current one
and adds it to the store's own balance, so an update replaces the previous number and the same
units are never counted twice. Of several suppliers of one product only the chosen one counts.

The own balance of a position is what the store bought or entered less what it sold under any
SKU of the position. Below zero it is a debt: units sold before they were bought. The debt is
covered by the orders already on their way, then by the supplier's units, which are therefore
not offered to the next buyer.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from uuid import UUID

from gorbusha.features.inventory.domain.markup import StoreMarkup, price_with_markup
from gorbusha.features.inventory.domain.products import (
    MANUAL,
    AssortmentItem,
    assortment_order,
    normalize_sku,
)
from gorbusha.features.inventory.domain.supply import (
    NO_DECISION,
    Decision,
    Listing,
    SupplyFacts,
    SupplySettings,
    is_broadcast,
    ranked,
)

SUPPLY = "supply"


@dataclass(frozen=True, slots=True)
class SupplyView:
    """Everything the positions of one store are made of besides its own goods."""

    settings: SupplySettings
    decisions: Mapping[str, Decision]
    listings: Mapping[str, Sequence[Listing]]
    # Какой это товар: строка магазина или купленный товар → ключ.
    keys: Mapping[UUID, str]
    # Страны, из которых поставщики везут модель, — для своих товаров без страны.
    similar: Mapping[UUID, tuple[str, ...]]
    incoming: Mapping[str, int]
    sold: Mapping[str, int]
    markup: StoreMarkup | None


def merge_supply(items: Iterable[AssortmentItem], view: SupplyView) -> tuple[AssortmentItem, ...]:
    """The store's goods and the broadcast ones, one position per product."""
    own: dict[str, list[AssortmentItem]] = {}
    merged: list[AssortmentItem] = []
    for item in items:
        ref = item.id or item.product_id
        if ref is None:
            merged.append(item)
        elif (key := view.keys.get(ref)) is not None:
            own.setdefault(key, []).append(item)
        else:
            merged.append(replace(item, similar_countries=view.similar.get(ref, ())))
    merged.extend(_own_position(key, rows, view) for key, rows in own.items())
    for key, listings in view.listings.items():
        if key in own:
            continue
        found = _supplier_position(key, listings, view)
        if found is not None:
            merged.append(found)
    return tuple(sorted(merged, key=assortment_order))


def balance_of(key: str, rows: Sequence[AssortmentItem], view: SupplyView) -> int:
    """The store's own units of a position; negative when it sold more than it had."""
    skus = {normalize_sku(row.sku) for row in rows} | {normalize_sku(key)}
    entered = sum(row.purchased + row.stock_adjustment for row in rows)
    settled = view.decisions.get(key, NO_DECISION).settled
    return entered + settled - sum(view.sold.get(sku, 0) for sku in skus)


def row_balance(row: AssortmentItem) -> int:
    """The units of one own row by its own SKU alone, before they are cut at zero."""
    return row.purchased + row.stock_adjustment - row.sold


def by_priority(rows: Sequence[AssortmentItem]) -> list[AssortmentItem]:
    """The rows of a position, the one it is shown by first: entered by hand, then the
    latest purchase."""
    return sorted(
        rows,
        key=lambda row: (
            row.source != MANUAL,
            0.0 if row.delivered_at is None else -row.delivered_at.timestamp(),
            normalize_sku(row.sku),
        ),
    )


def _own_position(key: str, rows: Sequence[AssortmentItem], view: SupplyView) -> AssortmentItem:
    decision = view.decisions.get(key, NO_DECISION)
    first, *others = by_priority(rows)
    balance = balance_of(key, rows, view)
    on_hand = [row for row in (first, *others) if row_balance(row) > 0] if balance > 0 else []
    costs = [row.purchase_price for row in on_hand if row.purchase_price is not None]
    own_price = next(
        (row.own_retail for row in (first, *others) if row.own_retail is not None), None
    )
    facts, retail = _supply_facts(
        key,
        view,
        _Own(
            balance=balance,
            cost=max(costs, default=None),
            idle_cost=first.purchase_price,
            price=own_price,
        ),
    )
    chosen = _chosen(key, view)
    category = next((row.category for row in (first, *others) if row.category.strip()), "")
    if not category and chosen is not None:
        category = _category(chosen, decision, view.settings)
    return replace(
        first,
        name=first.name or ("" if chosen is None else chosen.name),
        category=category,
        memory=first.memory or ("" if chosen is None else chosen.memory),
        color=first.color or ("" if chosen is None else chosen.color),
        country=first.country or ("" if chosen is None else chosen.identity.country),
        retail_price=retail,
        own_retail=own_price,
        purchased=sum(row.purchased for row in rows),
        sold=sum(view.sold.get(normalize_sku(sku), 0) for sku in _skus(key, rows)),
        stock=max(0, balance) + facts.offered,
        supply=replace(
            facts,
            skus=_skus(key, rows),
            rows=tuple(row.id for row in rows if row.id is not None),
            products=tuple(row.product_id for row in rows if row.product_id is not None),
        ),
    )


def _supplier_position(
    key: str, listings: Sequence[Listing], view: SupplyView
) -> AssortmentItem | None:
    decision = view.decisions.get(key, NO_DECISION)
    if not is_broadcast(view.settings, decision):
        return None
    chosen = next(iter(ranked(listings, view.settings, decision)), None)
    if chosen is None:
        return None
    facts, retail = _supply_facts(key, view, _Own(balance=balance_of(key, (), view)))
    return AssortmentItem(
        id=None,
        product_id=None,
        sku=key,
        name=chosen.name,
        supplier_name=chosen.supplier_name,
        purchase_price=chosen.price,
        retail_price=retail,
        purchased=0,
        sold=view.sold.get(normalize_sku(key), 0),
        stock_adjustment=0,
        stock=max(0, facts.balance) + facts.offered,
        source=SUPPLY,
        updated_at=None,
        category=_category(chosen, decision, view.settings),
        memory=chosen.memory,
        color=chosen.color,
        country=chosen.identity.country,
        supply=facts,
    )


@dataclass(frozen=True, slots=True)
class _Own:
    """The store's side of a position: its units, what they cost and its own price."""

    balance: int
    cost: Decimal | None = None
    # Закупочная цена строки, даже когда единиц на руках нет.
    idle_cost: Decimal | None = None
    price: Decimal | None = None


def _supply_facts(key: str, view: SupplyView, own: _Own) -> tuple[SupplyFacts, Decimal | None]:
    """The supplier's side of a position and the retail price of the whole of it."""
    decision = view.decisions.get(key, NO_DECISION)
    chosen = _chosen(key, view)
    incoming = view.incoming.get(key, 0)
    owed = max(0, -own.balance - incoming)
    free = 0 if chosen is None else max(0, chosen.available - owed)
    fixed = own.price if own.price is not None else decision.retail_price
    # Своя цена ниже закупочной: единицы поставщика по ней были бы проданы в убыток.
    below_cost = fixed is not None and chosen is not None and fixed < chosen.price
    offered = 0 if below_cost else free
    costs = [
        cost
        for cost in (own.cost, chosen.price if chosen is not None and offered > 0 else None)
        if cost is not None
    ]
    idle = own.idle_cost if chosen is None else chosen.price
    cost = max(costs, default=idle)
    markup = decision.markup or view.markup
    retail = fixed
    if retail is None and cost is not None and markup is not None:
        retail = price_with_markup(cost, markup)
    facts = SupplyFacts(
        sku=key,
        broadcast=chosen is not None,
        supplier_id=None if chosen is None else chosen.supplier_id,
        supplier_name="" if chosen is None else chosen.supplier_name,
        product_id=None if chosen is None else chosen.product_id,
        price=None if chosen is None else chosen.price,
        available=0 if chosen is None else chosen.available,
        offered=offered,
        balance=own.balance,
        incoming=incoming,
        suppliers=len({item.supplier_id for item in view.listings.get(key, ())}),
        below_cost=below_cost,
        cost=cost,
        markup=decision.markup,
        fixed_price=decision.retail_price,
        skus=(key,),
    )
    return facts, retail


def _chosen(key: str, view: SupplyView) -> Listing | None:
    decision = view.decisions.get(key, NO_DECISION)
    if not is_broadcast(view.settings, decision):
        return None
    return next(iter(ranked(view.listings.get(key, ()), view.settings, decision)), None)


def _category(chosen: Listing, decision: Decision, settings: SupplySettings) -> str:
    if decision.category is not None:
        return decision.category
    return settings.category_of(chosen.category)


def _skus(key: str, rows: Sequence[AssortmentItem]) -> tuple[str, ...]:
    """Every SKU of the position in one spelling each, the shown one first."""
    found: dict[str, str] = {}
    for row in by_priority(rows):
        if row.sku.strip():
            found.setdefault(normalize_sku(row.sku), row.sku)
    found.setdefault(normalize_sku(key), key)
    return tuple(found.values())
