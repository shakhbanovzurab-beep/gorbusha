"""The suppliers' goods in the store's showcase as the API speaks of them (ADR 0125)."""

from decimal import Decimal
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from gorbusha.features.inventory.application.supply_desk import (
    DecisionEdit,
    SupplyChange,
    SupplyOverview,
    SupplyPage,
)
from gorbusha.features.inventory.application.supply_goods import SupplyFilters, SupplyGood
from gorbusha.features.inventory.domain.markup import StoreMarkup
from gorbusha.features.inventory.domain.needs import Need, total_of
from gorbusha.features.inventory.domain.supply import SupplyFacts, SupplyScope

SupplySku = Annotated[str, Field(pattern=r"^GB-[0-9A-F]{12}$")]
type SupplyGoodsView = Literal["all", "overlaps", "shown", "hidden"]


class SupplyMarkupOut(BaseModel):
    """A markup the store gave one good."""

    kind: str
    value: Decimal


class ProductSupplyOut(BaseModel):
    """The supplier's side of one assortment row; the row's stock is own_units + offered."""

    sku: str
    broadcast: bool
    supplier_id: UUID | None
    supplier_name: str
    price: Decimal | None
    offered: int
    own_units: int
    balance: int
    incoming: int
    suppliers: int
    below_cost: bool
    markup: SupplyMarkupOut | None
    fixed_price: Decimal | None


class SupplySupplierOut(BaseModel):
    """One supplier and whether the showcase takes its goods."""

    id: UUID
    name: str
    goods: int
    enabled: bool


class SupplyOverviewOut(BaseModel):
    """The broadcast's setup and what it gives the showcase now."""

    enabled: bool
    scope: SupplyScope
    suppliers: list[SupplySupplierOut]
    goods: int
    broadcast: int
    overlaps: int
    unpriced: int


class SupplyPatchIn(BaseModel):
    """New general settings of the broadcast; an absent field stays."""

    model_config = ConfigDict(extra="forbid")

    scope: SupplyScope | None = None
    suppliers_off: list[UUID] | None = Field(default=None, max_length=200)

    def change(self) -> SupplyChange:
        """The change the desk applies."""
        off = None if self.suppliers_off is None else frozenset(self.suppliers_off)
        return SupplyChange(self.scope, off)


class SupplyOfferOut(BaseModel):
    """One supplier's price and stock of the good."""

    supplier_id: UUID
    supplier_name: str
    price: Decimal
    available: int
    chosen: bool
    excluded: bool


class SupplyGoodOut(BaseModel):
    """One product of the market with every supplier's offer and the store's decision."""

    sku: str
    name: str
    country: str
    category: str
    memory: str
    color: str
    offers: list[SupplyOfferOut]
    broadcast: bool
    preferred_supplier_id: UUID | None
    markup: SupplyMarkupOut | None
    fixed_price: Decimal | None
    retail_price: Decimal | None
    own_units: int


class SupplyGoodList(BaseModel):
    """One page of the market's goods."""

    items: list[SupplyGoodOut]
    next_cursor: str | None
    total: int


class SupplyFiltersIn(BaseModel):
    """Which goods of the market to show."""

    model_config = ConfigDict(extra="forbid")

    q: Annotated[str, Field(max_length=200)] = ""
    view: SupplyGoodsView = "all"
    supplier_id: UUID | None = None
    category: Annotated[str, Field(max_length=40)] = ""

    def filters(self) -> SupplyFilters:
        """The filters the desk applies."""
        return SupplyFilters(self.q, self.view, self.supplier_id, self.category)


class SupplyGoodsQueryIn(SupplyFiltersIn):
    """The filters with the page."""

    limit: Annotated[int, Field(ge=1, le=100)] = 50
    cursor: Annotated[str | None, Field(max_length=40)] = None


class SupplyPriceIn(BaseModel):
    """The price rule of one good."""

    model_config = ConfigDict(extra="forbid")

    markup_percent: Decimal | None = Field(default=None, ge=0, le=10000)
    retail_price: Decimal | None = Field(default=None, ge=0, le=999_999_999)

    @model_validator(mode="after")
    def _one_rule(self) -> Self:
        if self.markup_percent is not None and self.retail_price is not None:
            message = "a good takes a markup or a price, not both"
            raise ValueError(message)
        return self


class SupplyDecisionIn(BaseModel):
    """One decision for the named goods, or for every good that fits the filters.

    `supplier_id` null returns the choice to the cheapest supplier. `price` is one rule:
    `markup_percent` follows the supplier's price, `retail_price` is fixed, both absent
    return the good to the store's general markup.
    """

    model_config = ConfigDict(extra="forbid")

    skus: list[SupplySku] | None = Field(default=None, min_length=1, max_length=500)
    matching: SupplyFiltersIn | None = None
    included: bool | None = None
    supplier_id: UUID | None = None
    price: SupplyPriceIn | None = None

    @model_validator(mode="after")
    def _names_goods_once(self) -> Self:
        if (self.skus is None) == (self.matching is None):
            message = "name the goods by skus or by matching"
            raise ValueError(message)
        return self

    def wanted(self) -> tuple[str, ...] | SupplyFilters:
        """The goods the decision is about."""
        if self.matching is not None:
            return self.matching.filters()
        return tuple(self.skus or ())

    def edit(self) -> DecisionEdit:
        """The fields the request named."""
        price = self.price or SupplyPriceIn()
        return DecisionEdit(
            included=self.included,
            supplier_set="supplier_id" in self.model_fields_set,
            supplier_id=self.supplier_id,
            price_set=self.price is not None,
            markup_percent=price.markup_percent,
            retail_price=price.retail_price,
        )


class SupplyDecisionOut(BaseModel):
    """How many goods the decision reached."""

    updated: int


class SupplyNeedLineOut(BaseModel):
    """The units to take from one supplier, as an order line names them."""

    supplier_id: UUID
    supplier_name: str
    product_id: UUID
    country: str
    name: str
    price: Decimal
    quantity: int


class SupplyNeedOut(BaseModel):
    """One good buyers ordered and nobody has bought yet."""

    sku: str
    name: str
    country: str
    quantity: int
    lines: list[SupplyNeedLineOut]
    missing: int


class SupplyNeedList(BaseModel):
    """Everything to buy for the buyers' orders, at the suppliers' prices."""

    items: list[SupplyNeedOut]
    total: Decimal


def product_supply_out(facts: SupplyFacts | None) -> ProductSupplyOut | None:
    """The supplier's side of an assortment row."""
    if facts is None:
        return None
    return ProductSupplyOut(
        sku=facts.sku, broadcast=facts.broadcast, supplier_id=facts.supplier_id,
        supplier_name=facts.supplier_name, price=facts.price, offered=facts.offered,
        own_units=max(0, facts.balance), balance=facts.balance, incoming=facts.incoming,
        suppliers=facts.suppliers, below_cost=facts.below_cost,
        markup=_markup(facts.markup), fixed_price=facts.fixed_price,
    )  # fmt: skip


def overview_out(facts: SupplyOverview) -> SupplyOverviewOut:
    """The contract's view of the broadcast's setup."""
    return SupplyOverviewOut(
        enabled=facts.enabled, scope=facts.scope, goods=facts.goods, broadcast=facts.broadcast,
        overlaps=facts.overlaps, unpriced=facts.unpriced,
        suppliers=[
            SupplySupplierOut(id=item.id, name=item.name, goods=item.goods, enabled=item.enabled)
            for item in facts.suppliers
        ],
    )  # fmt: skip


def goods_out(page: SupplyPage) -> SupplyGoodList:
    """The contract's view of one page of goods."""
    return SupplyGoodList(
        items=[_good(item) for item in page.items], next_cursor=page.next_cursor, total=page.total
    )


def needs_out(needs: tuple[Need, ...]) -> SupplyNeedList:
    """The contract's view of what the store has to buy."""
    return SupplyNeedList(
        items=[SupplyNeedOut.model_validate(need, from_attributes=True) for need in needs],
        total=total_of(needs),
    )


def _good(good: SupplyGood) -> SupplyGoodOut:
    return SupplyGoodOut(
        sku=good.sku, name=good.name, country=good.country, category=good.category,
        memory=good.memory, color=good.color, broadcast=good.broadcast,
        preferred_supplier_id=good.preferred_supplier_id, markup=_markup(good.markup),
        fixed_price=good.fixed_price, retail_price=good.retail_price, own_units=good.own_units,
        offers=[SupplyOfferOut.model_validate(item, from_attributes=True) for item in good.offers],
    )  # fmt: skip


def _markup(markup: StoreMarkup | None) -> SupplyMarkupOut | None:
    return None if markup is None else SupplyMarkupOut(kind=markup.kind.value, value=markup.value)
