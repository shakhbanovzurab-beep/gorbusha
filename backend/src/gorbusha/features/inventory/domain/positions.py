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

from gorbusha.features.inventory.domain.filing import NO_FILING, Filing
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
    # Куда в дереве магазина ложатся товары поставщиков (ADR 0128).
    filing: Filing = NO_FILING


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
    ordered = by_priority(rows)
    balance = balance_of(key, rows, view)
    own = _own_side(ordered, balance)
    facts, retail = _supply_facts(key, view, own)
    chosen = _chosen(key, view)
    skus = _skus(key, rows)
    return replace(
        _described(ordered[0], chosen),
        category=_own_category(key, ordered, chosen, view),
        retail_price=retail,
        own_retail=own.price,
        purchased=sum(row.purchased for row in rows),
        sold=sum(view.sold.get(normalize_sku(sku), 0) for sku in skus),
        stock=max(0, balance) + facts.offered,
        supply=replace(
            facts,
            skus=skus,
            rows=tuple(row.id for row in rows if row.id is not None),
            products=tuple(row.product_id for row in rows if row.product_id is not None),
        ),
    )


def _own_side(ordered: Sequence[AssortmentItem], balance: int) -> _Own:
    """What the store's rows of a position cost and sell at, the shown row first."""
    on_hand = [row for row in ordered if row_balance(row) > 0] if balance > 0 else []
    costs = [row.purchase_price for row in on_hand if row.purchase_price is not None]
    prices = (row.own_retail for row in ordered if row.own_retail is not None)
    return _Own(
        balance=balance,
        cost=max(costs, default=None),
        idle_cost=ordered[0].purchase_price,
        price=next(prices, None),
    )


def _described(row: AssortmentItem, chosen: Listing | None) -> AssortmentItem:
    """The store's row; what it does not say about the good, the supplier's listing does."""
    if chosen is None:
        return row
    return replace(
        row,
        name=row.name or chosen.name,
        memory=row.memory or chosen.memory,
        color=row.color or chosen.color,
        country=row.country or chosen.identity.country,
    )


def _own_category(
    key: str, ordered: Sequence[AssortmentItem], chosen: Listing | None, view: SupplyView
) -> str:
    """The first category the store gave a row of the position, or the broadcast's."""
    category = next((row.category for row in ordered if row.category.strip()), "")
    if category or chosen is None:
        return category
    return _category(key, view)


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
        category=_category(key, view),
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
    fixed = own.price if own.price is not None else decision.retail_price
    # Своя цена ниже закупочной: единицы поставщика по ней были бы проданы в убыток.
    below_cost = fixed is not None and chosen is not None and fixed < chosen.price
    offered = 0 if below_cost else _free_units(chosen, max(0, -own.balance - incoming))
    cost = _unit_cost(own, chosen, offered)
    facts = SupplyFacts(
        sku=key,
        broadcast=chosen is not None,
        supplier_id=None,
        supplier_name="",
        product_id=None,
        price=None,
        available=0,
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
    if chosen is not None:
        facts = replace(
            facts,
            supplier_id=chosen.supplier_id,
            supplier_name=chosen.supplier_name,
            product_id=chosen.product_id,
            price=chosen.price,
            available=chosen.available,
        )
    return facts, _retail(fixed, cost, decision.markup or view.markup)


def _free_units(chosen: Listing | None, owed: int) -> int:
    """The supplier's units left after the ones the store has already sold."""
    return 0 if chosen is None else max(0, chosen.available - owed)


def _unit_cost(own: _Own, chosen: Listing | None, offered: int) -> Decimal | None:
    """The dearest unit of the position; with none on sale, what the next one would cost."""
    if chosen is None:
        return own.idle_cost if own.cost is None else own.cost
    if own.cost is None:
        return chosen.price
    return max(own.cost, chosen.price) if offered > 0 else own.cost


def _retail(
    fixed: Decimal | None, cost: Decimal | None, markup: StoreMarkup | None
) -> Decimal | None:
    """The price set by hand, otherwise the markup over the cost."""
    if fixed is not None or cost is None or markup is None:
        return fixed
    return price_with_markup(cost, markup)


def _chosen(key: str, view: SupplyView) -> Listing | None:
    decision = view.decisions.get(key, NO_DECISION)
    if not is_broadcast(view.settings, decision):
        return None
    return next(iter(ranked(view.listings.get(key, ()), view.settings, decision)), None)


def _category(key: str, view: SupplyView) -> str:
    """The store's word about this good, else the place its category tree gives the good."""
    decided = view.decisions.get(key, NO_DECISION).category
    return view.filing.place(key).name if decided is None else decided


def _skus(key: str, rows: Sequence[AssortmentItem]) -> tuple[str, ...]:
    """Every SKU of the position in one spelling each, the shown one first."""
    found: dict[str, str] = {}
    for row in by_priority(rows):
        if row.sku.strip():
            found.setdefault(normalize_sku(row.sku), row.sku)
    found.setdefault(normalize_sku(key), key)
    return tuple(found.values())
