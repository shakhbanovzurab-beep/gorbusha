"""Leo's store purchase as the model sees it: the plan and the order it places (ADR 0098 LO-D7)."""

from datetime import timedelta
from decimal import Decimal
from typing import Final, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from gorbusha.core.agent_tools.spec import Reversibility, ToolEffect, ToolSpec
from gorbusha.features.orders.channels.agent_purchase_words import PURCHASE_WORDING

TOOLSET: Final = "orders"


class Strict(BaseModel):
    """Arguments the model sends: a field the schema lacks is refused."""

    model_config = {"extra": "forbid"}


class WantedItem(Strict):
    """One product the store wants, and how many."""

    query: str = Field(
        min_length=2,
        max_length=200,
        description=(
            "The product in the words its listings carry: brand, model, memory, colour, "
            "e.g. 'iPhone 18 256GB Black'."
        ),
    )
    quantity: int = Field(ge=1, le=9999, description="How many units.")
    country: str | None = Field(
        default=None,
        pattern=r"^[A-Za-z]{2}$",
        description="Two-letter code of the country the goods come from, e.g. JP; null for any.",
    )
    product: str | None = Field(
        default=None,
        max_length=300,
        description="The `product` of a variant from an earlier answer, to pick it among several.",
    )
    max_price: Decimal | None = Field(
        default=None, gt=0, description="The highest unit price the person accepts; null for none."
    )


class PlanPurchase(Strict):
    """Everything the store wants to buy in one purchase."""

    items: list[WantedItem] = Field(min_length=1, max_length=30, description="The wanted goods.")


class Variant(BaseModel):
    """One product the words fit, when they fit several."""

    product: str = Field(description="Its key: pass it back as `product` to choose it.")
    name: str = Field(description="Its name at the cheapest supplier.")
    storage: str | None = Field(description="Its memory.")
    color: str | None = Field(description="Its colour.")
    countries: list[str] = Field(description="Countries the suppliers have it from.")
    best_price: Decimal = Field(description="The lowest unit price over its listings.")
    suppliers: int = Field(description="How many suppliers list it.")


class ItemPlan(BaseModel):
    """What became of one wanted item."""

    item: int = Field(description="Its place in the request, from 0.")
    status: Literal["planned", "short", "choose", "not_found"] = Field(
        description=(
            "planned: bought in full; short: not enough stock anywhere; choose: the words fit "
            "several products, see variants; not_found: no listing fits."
        )
    )
    product: str | None = Field(description="The product planned, when one was.")
    name: str | None = Field(description="Its name, when one was planned.")
    wanted: int = Field(description="Units wanted.")
    planned: int = Field(description="Units the plan buys.")
    variants: list[Variant] = Field(description="The products to choose from, for `choose`.")


class PlanLine(BaseModel):
    """Units of one item bought from one supplier's listing."""

    item: int = Field(description="The wanted item it buys.")
    supplier_id: UUID = Field(description="The supplier's id.")
    supplier: str = Field(description="The supplier's name.")
    product_id: UUID = Field(description="The listing's product id, for orders.purchase.")
    name: str = Field(description="The product's name at this supplier.")
    country: str | None = Field(description="The country the listing's goods come from.")
    quantity: int = Field(description="Units.")
    price: Decimal = Field(description="Unit price an order is charged now.")
    sum: Decimal = Field(description="quantity × price.")


class SupplierTotal(BaseModel):
    """One supplier's part of the purchase."""

    supplier_id: UUID = Field(description="The supplier's id.")
    supplier: str = Field(description="The supplier's name.")
    units: int = Field(description="Units bought there.")
    subtotal: Decimal = Field(description="What its order costs.")
    min_order: int = Field(description="Its minimum order; 0 for none.")


class PurchasePlan(BaseModel):
    """The cheapest purchase of the wanted goods the market allows now."""

    items: list[ItemPlan] = Field(description="Each wanted item's outcome, in request order.")
    lines: list[PlanLine] = Field(description="What to buy where: pass them to orders.purchase.")
    suppliers: list[SupplierTotal] = Field(description="One order per supplier.")
    total: Decimal = Field(description="The purchase's total.")
    currency: str = Field(description="The currency of every price.")
    exact: bool = Field(
        description="Whether the total is proven the lowest possible; false only when minimum "
        "orders forced a choice that a cheaper split might beat."
    )
    single_supplier_total: Decimal | None = Field(
        description="The cheapest total from one supplier alone, when one holds everything."
    )
    saving: Decimal | None = Field(description="single_supplier_total minus total, when known.")


class PurchaseLine(Strict):
    """One line of the purchase, as orders.plan_purchase gave it."""

    supplier_id: UUID = Field(description="The supplier's id.")
    product_id: UUID = Field(description="The listing's product id.")
    quantity: int = Field(ge=1, le=9999, description="Units.")
    price: Decimal = Field(
        gt=0, description="The unit price the plan gave; a changed price refuses the purchase."
    )


class Purchase(Strict):
    """The lines to place, one order per supplier."""

    lines: list[PurchaseLine] = Field(min_length=1, max_length=50, description="The lines.")


class OrderMade(BaseModel):
    """One order the purchase placed."""

    id: UUID = Field(description="The order's id.")
    number: str = Field(description="Its number.")
    supplier: str = Field(description="Its supplier.")
    total: Decimal = Field(description="Its total.")


class Purchased(BaseModel):
    """The orders placed."""

    orders: list[OrderMade] = Field(description="One per supplier.")
    total: Decimal = Field(description="Their total.")


PLAN: Final = ToolSpec(
    name="orders.plan_purchase",
    toolset=TOOLSET,
    description=(
        "Plan a store's purchase of a list of goods at the lowest total. Finds every "
        "supplier's listing of each exact product (same model, memory and colour; the country "
        "when asked), takes current prices and stock, honours each supplier's minimum order and "
        "splits lines across suppliers where that is cheaper. Returns the lines with suppliers, "
        "prices and sums, what is short, the saving against the best single supplier, and the "
        "variants to choose from when the words fit several products. Place it with "
        "orders.purchase."
    ),
    input=PlanPurchase,
    output=PurchasePlan,
    effect=ToolEffect.READ,
    result_budget=6_000,
    timeout=timedelta(seconds=20),
)
PURCHASE: Final = ToolSpec(
    name="orders.purchase",
    toolset=TOOLSET,
    description=(
        "Place a store's purchase planned by orders.plan_purchase: one order per supplier with "
        "exactly these lines. The person approves a card with every line, price and the total. "
        "Prices and stock are checked again first: a changed price, missing stock or an "
        "unfinished draft refuses it instead of buying otherwise."
    ),
    input=Purchase,
    output=Purchased,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.IRREVERSIBLE,
    invalidates=("orders",),
    result_budget=1_000,
    timeout=timedelta(seconds=40),
    previews=(PURCHASE_WORDING,),
)
PURCHASE_TOOLS: Final = (PLAN, PURCHASE)
