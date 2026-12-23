"""One showcase position per product: own units, one supplier's units, debts and prices."""

import uuid
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from gorbusha.features.inventory.domain.markup import MarkupKind, StoreMarkup
from gorbusha.features.inventory.domain.positions import SupplyView, merge_supply
from gorbusha.features.inventory.domain.products import MANUAL, PURCHASE, AssortmentItem
from gorbusha.features.inventory.domain.supply import Decision, SupplyScope, SupplySettings

KEY = "GB-0123456789AB"
WHALE, OTHER = uuid.UUID(int=1), uuid.UUID(int=2)
NOW = datetime(2026, 12, 23, tzinfo=UTC)
TEN_PERCENT = StoreMarkup(MarkupKind.PERCENT, Decimal(10))


PRODUCT = uuid.UUID(int=9)


@dataclass(frozen=True)
class Id:
    model: str = "GB-MODEL"
    key: str = KEY
    country: str = "IT"


@dataclass(frozen=True)
class Offer:
    supplier_id: uuid.UUID
    price: Decimal
    available: int
    identity: Id = Id()
    supplier_name: str = "Кит"
    product_id: uuid.UUID = PRODUCT
    place: str = "IT"
    name: str = "iPhone 18 Pro 256GB Black"
    category: str = "phones"
    memory: str = "256 GB"
    color: str = "black"


def offer(supplier: uuid.UUID = WHALE, price: int = 100_000, available: int = 10) -> Offer:
    return Offer(supplier, Decimal(price), available)


def manual(sku: str = "M-1", stock: int = 1, sold: int = 0, **changes: object) -> AssortmentItem:
    item = AssortmentItem(
        id=uuid.uuid4(), product_id=None, sku=sku, name="Apple iPhone 18 Pro 256Gb Black",
        supplier_name="", purchase_price=None, retail_price=None, purchased=0, sold=sold,
        stock_adjustment=stock, stock=max(0, stock - sold), source=MANUAL, updated_at=NOW,
        country="Италия",
    )  # fmt: skip
    return replace(item, **changes)  # type: ignore[arg-type]  # поля задаёт сам тест


def bought(sku: str, purchased: int, sold: int = 0) -> AssortmentItem:
    return AssortmentItem(
        id=None, product_id=uuid.uuid4(), sku=sku, name="iPhone 18 Pro 256GB Black",
        supplier_name="Кит", purchase_price=Decimal(95_000), retail_price=None,
        purchased=purchased, sold=sold, stock_adjustment=0, stock=max(0, purchased - sold),
        source=PURCHASE, updated_at=NOW, delivered_at=NOW,
    )  # fmt: skip


def view(
    *offers: Offer,
    own: tuple[AssortmentItem, ...] = (),
    decision: Decision | None = None,
    settings: SupplySettings | None = None,
    incoming: int = 0,
    sold: dict[str, int] | None = None,
) -> SupplyView:
    keys = {ref: KEY for item in own if (ref := item.id or item.product_id) is not None}
    rows = {item.sku.casefold(): item.sold for item in own}
    return SupplyView(
        settings=settings or SupplySettings(enabled=True),
        decisions={} if decision is None else {KEY: decision},
        listings={KEY: offers} if offers else {},
        keys=keys,
        similar={},
        incoming={KEY: incoming},
        sold=rows | (sold or {}),
        markup=TEN_PERCENT,
    )


def only(items: tuple[AssortmentItem, ...]) -> AssortmentItem:
    assert len(items) == 1
    return items[0]


def test_ten_at_the_supplier_and_one_of_the_store_are_one_position_of_eleven() -> None:
    own = manual(stock=1)
    item = only(merge_supply((own,), view(offer(available=10), own=(own,))))
    assert (item.stock, item.id, item.sku) == (11, own.id, "M-1")
    assert item.supply is not None
    assert (item.supply.balance, item.supply.offered) == (1, 10)


@given(st.lists(st.integers(0, 500), min_size=1, max_size=8), st.integers(0, 50))
def test_a_supplier_update_replaces_the_previous_stock(updates: list[int], mine: int) -> None:
    own = manual(stock=mine)
    for available in updates:
        item = only(merge_supply((own,), view(offer(available=available), own=(own,))))
        assert item.stock == mine + available


def test_two_suppliers_of_one_product_are_one_position_of_the_chosen_one() -> None:
    cheap, dear = offer(WHALE, 100_000, 3), offer(OTHER, 101_000, 7)
    assert only(merge_supply((), view(cheap, dear))).stock == 3
    chosen = only(merge_supply((), view(cheap, dear, decision=Decision(supplier_id=OTHER))))
    assert (chosen.stock, chosen.purchase_price) == (7, Decimal(101_000))


def test_a_sold_out_preferred_supplier_gives_way_until_it_has_the_good_again() -> None:
    decision = Decision(supplier_id=OTHER)
    out = only(merge_supply((), view(offer(), offer(OTHER, 101_000, 0), decision=decision)))
    assert out.supply is not None
    assert out.supply.supplier_id == WHALE
    back = only(merge_supply((), view(offer(), offer(OTHER, 101_000, 1), decision=decision)))
    assert back.supply is not None
    assert back.supply.supplier_id == OTHER


def test_the_individual_markup_beats_the_general_one_and_a_fixed_price_beats_both() -> None:
    general = only(merge_supply((), view(offer())))
    single = Decision(markup=StoreMarkup(MarkupKind.PERCENT, Decimal(20)))
    fixed = Decision(retail_price=Decimal(125_000))
    assert general.retail_price == Decimal(110_000)
    assert only(merge_supply((), view(offer(), decision=single))).retail_price == Decimal(120_000)
    assert only(merge_supply((), view(offer(), decision=fixed))).retail_price == Decimal(125_000)


def test_without_any_markup_a_broadcast_good_has_no_price() -> None:
    assert only(merge_supply((), replace(view(offer()), markup=None))).retail_price is None


def test_units_that_would_sell_below_their_cost_are_not_offered() -> None:
    own = manual(stock=1, own_retail=Decimal(90_000), retail_price=Decimal(90_000))
    item = only(merge_supply((own,), view(offer(price=100_000), own=(own,))))
    assert (item.stock, item.retail_price) == (1, Decimal(90_000))
    assert item.supply is not None
    assert item.supply.below_cost


def test_a_unit_sold_before_purchase_is_not_sold_twice_and_settles_on_delivery() -> None:
    sold = {KEY.casefold(): 1}
    ordered_by_buyer = only(merge_supply((), view(offer(available=10), sold=sold)))
    assert ordered_by_buyer.stock == 9
    # Магазин заказал единицу: поставщик держит её в резерве, она уже в пути.
    on_the_way = only(merge_supply((), view(offer(available=9), sold=sold, incoming=1)))
    assert on_the_way.stock == 9
    delivered = bought("SUP-1", 1)
    settled = only(
        merge_supply((delivered,), view(offer(available=9), own=(delivered,), sold=sold))
    )
    assert settled.stock == 9
    assert settled.supply is not None
    assert settled.supply.balance == 0


def test_a_removed_or_unselected_good_keeps_only_the_store_s_units() -> None:
    own = manual(stock=2)
    out = Decision(included=False)
    assert only(merge_supply((own,), view(offer(), own=(own,), decision=out))).stock == 2
    assert merge_supply((), view(offer(), decision=out)) == ()
    selected = SupplySettings(enabled=True, scope=SupplyScope.SELECTED)
    assert merge_supply((), view(offer(), settings=selected)) == ()
    chosen = view(offer(), settings=selected, decision=Decision(included=True))
    assert only(merge_supply((), chosen)).stock == 10


def test_a_supplier_left_out_of_the_broadcast_supplies_nothing() -> None:
    settings = SupplySettings(enabled=True, suppliers_off=frozenset({WHALE}))
    assert merge_supply((), view(offer(), settings=settings)) == ()
    left = only(merge_supply((), view(offer(), offer(OTHER, 105_000, 4), settings=settings)))
    assert left.stock == 4


def test_own_goods_of_one_product_do_not_stand_as_two_cards() -> None:
    mine, theirs = manual(stock=1), bought("SUP-1", 5, sold=2)
    item = only(merge_supply((mine, theirs), view(offer(available=10), own=(mine, theirs))))
    assert (item.stock, item.id) == (14, mine.id)
    assert item.supply is not None
    assert item.supply.skus == ("M-1", "SUP-1", KEY)
