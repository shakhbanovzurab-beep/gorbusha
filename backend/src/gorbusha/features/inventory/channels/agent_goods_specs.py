"""`inventory.products` as the model sees it: the store's goods, their money and how they sell."""

from datetime import date, timedelta
from decimal import Decimal
from typing import Final, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from gorbusha.core.agent_tools.spec import ToolEffect, ToolSpec

TOOLSET: Final = "inventory"


class Strict(BaseModel):
    """Arguments the model sends: a field the schema lacks is refused."""

    model_config = {"extra": "forbid"}


class ListGoods(Strict):
    query: str = Field(default="", max_length=120, description="Words of a name or SKU.")
    stock: Literal["all", "in", "out", "negative"] = Field(
        default="all", description="all, in stock, out of stock, or below zero."
    )
    category: str | None = Field(
        default=None,
        max_length=120,
        description="Only this exact category. Empty lists goods without one, null lists all.",
    )
    runs_out_days: int | None = Field(
        default=None,
        ge=0,
        le=3_650,
        description="Only goods whose stock lasts at most this many days at the sales of the "
        "last 30, sold-out ones included, soonest first.",
    )
    unsold_days: int | None = Field(
        default=None,
        ge=1,
        le=3_650,
        description="Only goods on hand with no paid sale in this many days, longest first.",
    )
    limit: int = Field(default=30, ge=1, le=100, description="How many goods to return.")
    cursor: str | None = Field(
        default=None,
        max_length=4_000,
        description="The previous page's next_cursor; null for the first page.",
    )
    view: Literal["full", "compact"] = Field(
        default="full",
        description="full pages complete goods; compact returns the whole filtered list at once "
        "as SKU<TAB>name lines, for classifying a large assortment.",
    )


class GoodPace(BaseModel):
    """How a good sells, counted by the server from paid sales."""

    sold_30_days: int = Field(description="Units sold in the last 30 business days.")
    days_left: int | None = Field(
        description="Whole days the stock lasts at that pace; null when nothing sold in them."
    )
    last_sold: date | None = Field(description="The last day it sold; null when it never did.")
    delivered: date | None = Field(
        description="When it last arrived from a platform supplier; null for a manual item."
    )


class Good(BaseModel):
    """One good the store sells."""

    id: UUID | None = Field(description="Its row: a manual item's id, or a bought good's settings.")
    product_id: UUID | None = Field(description="The platform product a bought good comes from.")
    sku: str = Field(description="Its SKU.")
    name: str = Field(description="Its name.")
    supplier: str = Field(description="Who it was bought from, or who ships it.")
    source: str = Field(
        description="purchase: bought on the platform; manual: added by hand; supply: a "
        "supplier's good the store shows and buys only after its own buyer orders."
    )
    category: str = Field(description="Its category; an empty string means uncategorized.")
    purchase_price: Decimal | None = Field(
        description="What a unit cost the store, or costs at the supplier."
    )
    retail_price: Decimal | None = Field(description="What the store sells a unit at.")
    stock: int = Field(description="Units for sale: the store's own and the supplier's.")
    supplier_stock: int = Field(
        default=0,
        description="How many of them a supplier holds: the store has not bought these.",
    )
    sold_all_time: int = Field(description="Units sold since the store started.")
    pace: GoodPace | None = Field(
        default=None, description="How it sells; only with runs_out_days or unsold_days."
    )


class Goods(BaseModel):
    goods: list[Good] = Field(description="The goods, as the page lists them.")
    compact: str | None = Field(
        default=None,
        description="For view=compact: all matching goods as SKU<TAB>name lines; null otherwise.",
    )
    total: int = Field(description="How many goods match the filters.")
    units: int = Field(description="Units on hand of every matching good, not of this page.")
    supplier_units: int = Field(
        default=0,
        description="Units of them at the suppliers, not bought yet; no value below counts them.",
    )
    purchase_value: Decimal = Field(
        description="What the stock of every matching good cost: units × purchase price."
    )
    retail_value: Decimal = Field(description="What that stock sells for: units × retail price.")
    windows: str | None = Field(
        default=None, description="The days the pace was counted over; name them in the answer."
    )
    next_cursor: str | None = Field(
        description="Pass as cursor for the next page; null at the last page."
    )
    default_markup_kind: str = Field(description="The store markup: percent or fixed.")
    default_markup_value: Decimal = Field(
        description="Its value; it prices only goods with no retail price of their own."
    )


GOODS: Final = ToolSpec(
    name="inventory.products",
    toolset=TOOLSET,
    description=(
        "List the goods the store sells (the My products page): bought on the platform, added by "
        "hand, or shown from a supplier's stock and bought on demand: SKU, supplier, category, "
        "unit cost, retail price, units sold and on hand; the "
        "totals cover every good that fits. What runs out: runs_out_days; what does not sell: "
        "unsold_days. Pass next_cursor as cursor until it is null to read everything, limit 50 "
        "or less for whole pages; for a taxonomy call once with view='compact'."
    ),
    input=ListGoods,
    output=Goods,
    effect=ToolEffect.READ,
    result_budget=24_000,
    timeout=timedelta(seconds=10),
    step_detail="query",
)
