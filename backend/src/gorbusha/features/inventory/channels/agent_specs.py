"""Leo's `inventory` toolset as the model sees it: the store's own goods (ADR 0098 package 4).

A store's "My products" are the goods it bought on the platform and the items it added by hand,
with their stock and the retail price it sells at; its markup prices every bought good that has
no retail price of its own. Prices and stock are the store's own data, so changing them can be
undone and Leo makes the change itself in a clean run; removing an item cannot, so it waits.
"""

from datetime import timedelta
from decimal import Decimal
from typing import Final, Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from gorbusha.core.agent_tools.previews import PreviewWording
from gorbusha.core.agent_tools.spec import Reversibility, ToolEffect, ToolSpec
from gorbusha.features.inventory.channels.agent_category_specs import (
    CATEGORIES,
    CATEGORY,
    DELETE_CATEGORY,
)
from gorbusha.features.inventory.channels.agent_rule_specs import GoodsRule
from gorbusha.features.inventory.channels.agent_taxonomy_specs import TAXONOMY
from gorbusha.features.inventory.channels.agent_words import CHANGE_WORDING, REMOVE_ALL_WORDING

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
        description="Only goods in this exact category; an empty string lists goods without a "
        "category; null lists every category.",
    )
    limit: int = Field(default=30, ge=1, le=100, description="How many goods to return.")
    cursor: str | None = Field(
        default=None,
        max_length=4_000,
        description="The next_cursor from the previous page; null for the first page.",
    )
    view: Literal["full", "compact"] = Field(
        default="full",
        description=(
            "full pages complete goods; compact returns the whole filtered list at once as "
            "SKU<TAB>name lines in compact (ignore limit/cursor) for classifying a large "
            "assortment."
        ),
    )


class Good(BaseModel):
    """One good the store sells."""

    id: UUID | None = Field(description="Its row: a manual item's id, or a bought good's settings.")
    product_id: UUID | None = Field(description="The platform product a bought good comes from.")
    sku: str = Field(description="Its SKU.")
    name: str = Field(description="Its name.")
    supplier: str = Field(description="Who it was bought from.")
    source: str = Field(description="bought on the platform, or manual.")
    category: str = Field(description="Its category; an empty string means uncategorized.")
    purchase_price: Decimal | None = Field(description="What a unit cost the store.")
    retail_price: Decimal | None = Field(description="What the store sells a unit at.")
    stock: int = Field(description="Units on hand: bought − sold + correction.")
    sold: int = Field(description="Units sold.")


class Goods(BaseModel):
    goods: list[Good] = Field(description="The goods, as the page lists them.")
    compact: str | None = Field(
        default=None,
        description="For view=compact: all matching goods as SKU<TAB>name lines; null otherwise.",
    )
    total: int = Field(description="How many goods match the filters.")
    units: int = Field(description="Units on hand of every matching good, not of this page.")
    purchase_value: Decimal = Field(
        description="What the stock of every matching good cost: units × purchase price."
    )
    retail_value: Decimal = Field(description="What that stock sells for: units × retail price.")
    next_cursor: str | None = Field(
        description="Pass as cursor for the next page; null at the last page."
    )
    markup_kind: str = Field(description="The store markup: percent or fixed.")
    markup_value: Decimal = Field(description="Its value; it prices goods with no retail price.")


class GoodChange(Strict):
    """New values of one good; null keeps a field."""

    product_id: UUID | None = Field(default=None, description="A bought good's product_id.")
    id: UUID | None = Field(default=None, description="A manual item's id.")
    category: str | None = Field(
        default=None,
        max_length=120,
        description="New category; empty means uncategorized.",
    )
    retail_price: Decimal | None = Field(default=None, gt=0, description="New retail price.")
    stock: int | None = Field(default=None, ge=0, le=1_000_000, description="Units on hand now.")


class EditGoods(Strict):
    """One rule for every good that fits, or named goods each with values of its own."""

    rule: GoodsRule | None = Field(
        default=None,
        description="One change for every good that fits, however many.",
    )
    changes: list[GoodChange] | None = Field(
        default=None,
        min_length=1,
        max_length=100,
        description="Named goods with their own new values, up to 100 per call.",
    )

    @model_validator(mode="after")
    def one_form(self) -> EditGoods:
        """Either a rule or named goods, never both, never neither."""
        if (self.rule is None) == (self.changes is None):
            message = "give either rule or changes"
            raise ValueError(message)
        return self


class NewItem(Strict):
    sku: str = Field(min_length=1, max_length=80, description="Its SKU, unique in the store.")
    name: str = Field(min_length=1, max_length=300, description="Its name.")
    supplier_name: str = Field(default="", max_length=200, description="Where it comes from.")
    category: str = Field(default="", max_length=120, description="Category; empty means none.")
    purchase_price: Decimal | None = Field(default=None, ge=0, description="Unit cost.")
    retail_price: Decimal | None = Field(default=None, gt=0, description="Retail price.")
    stock: int = Field(default=0, ge=0, le=1_000_000, description="Units on hand.")


class AddGoods(Strict):
    items: list[NewItem] = Field(min_length=1, max_length=20, description="The items to add.")


class RemoveGoods(Strict):
    """Goods to remove: up to 50 row ids, or every good in My products."""

    ids: list[UUID] | None = Field(
        default=None,
        min_length=1,
        max_length=50,
        description="Row ids of up to 50 goods; omit when all is true.",
    )
    all: bool = Field(
        default=False,
        description=(
            "Remove every good in My products in one call and one card instead of batches."
        ),
    )

    @model_validator(mode="after")
    def one_form(self) -> RemoveGoods:
        """Either selected row ids or every good, never both, never neither."""
        if (self.ids is None) == (not self.all):
            message = "give either ids or all"
            raise ValueError(message)
        return self


class SetMarkup(Strict):
    kind: Literal["percent", "fixed"] = Field(description="A share of the cost, or a fixed sum.")
    value: Decimal = Field(ge=0, le=1_000_000, description="The markup's value.")


class Changed(BaseModel):
    """What a change did."""

    done: int = Field(description="Goods changed.")
    refused: list[str] = Field(description="Codes of the goods that refused, in order.")
    changed: bool = Field(default=True, description="True when at least one good actually changed.")


class RuleFigures(BaseModel):
    """What one rule did to the goods that fit it, counted by the server."""

    matched: int = Field(description="Goods that fit the filters.")
    skipped: int = Field(
        description="Fitting goods left alone: no price or cost to count from, or a new price "
        "not above zero."
    )
    skipped_skus: list[str] = Field(description="Their SKUs, the first 20.")
    below_cost: int = Field(description="Changed goods whose new price is under their unit cost.")
    retail_value_before: Decimal = Field(
        description="Units on hand × retail price of the repriced goods, before."
    )
    retail_value_after: Decimal = Field(description="The same units at the new prices.")
    examples: list[str] = Field(description="The first changed goods, before → after.")


class Edited(Changed):
    """What an edit did; `rule` only when the change was a rule."""

    rule: RuleFigures | None = Field(default=None, description="The rule's figures.")


def _write(
    name: str, description: str, models: tuple[type[BaseModel], type[BaseModel]],
    reversibility: Reversibility, previews: tuple[PreviewWording, ...] = (CHANGE_WORDING,),
) -> ToolSpec[BaseModel, BaseModel]:  # fmt: skip
    return ToolSpec(
        name=name, toolset=TOOLSET, description=description, input=models[0], output=models[1],
        effect=ToolEffect.WRITE, reversibility=reversibility, invalidates=("inventory",),
        result_budget=800, timeout=timedelta(seconds=30), previews=previews,
        changed_field="changed",
    )  # fmt: skip


GOODS: Final = ToolSpec(
    name="inventory.products",
    toolset=TOOLSET,
    description=(
        "List the store's own goods (the My products page): bought on the platform and added "
        "by hand, with SKU, supplier, category, unit cost, retail price, units sold and on "
        "hand, and the store markup that prices goods without a retail price. Filter by words, "
        "stock and category (empty category lists uncategorized). Pass next_cursor as cursor "
        "until it is null to read the whole assortment; there is no page or call limit. Keep "
        "limit at 50 or less for whole pages; for a global analysis or taxonomy call once with "
        "view='compact'."
    ),
    input=ListGoods,
    output=Goods,
    effect=ToolEffect.READ,
    result_budget=24_000,
    timeout=timedelta(seconds=10),
    step_detail="query",
)
EDIT: Final = _write(
    "inventory.edit",
    "Change the category, retail price or units on hand of the store's goods. When one change "
    "fits all goods, a category, a supplier or goods with a word in the name — raise by 10 %, "
    "price at cost plus 25 %, move to a category — pass rule: one call changes every good that "
    "fits, and the server counts the prices; never list goods or count their prices yourself for "
    "that. Pass changes only when goods get values of their own: a bought good by product_id, a "
    "manual item by id, as inventory.products lists them. Changing a value to what it already is "
    "changes nothing.",
    (EditGoods, Edited), Reversibility.REVERSIBLE,
)  # fmt: skip
ADD: Final = _write(
    "inventory.add",
    "Add up to 20 items the store sells but did not buy on the platform, with SKU, name, "
    "category, cost, retail price and units on hand.",
    (AddGoods, Changed), Reversibility.REVERSIBLE,
)  # fmt: skip
REMOVE: Final = _write(
    "inventory.remove",
    "Remove goods from My products. For a request to delete all goods, call once with "
    "all=true and no ids: the whole list is one call and one card, never page and delete in "
    "batches. Otherwise pass up to 50 row ids. A manual item is deleted; a bought good is "
    "hidden from My products while its orders stay.",
    (RemoveGoods, Changed), Reversibility.IRREVERSIBLE,
    previews=(CHANGE_WORDING, REMOVE_ALL_WORDING),
)  # fmt: skip
MARKUP: Final = _write(
    "inventory.markup",
    "Set the store markup that prices every bought good without its own retail price, and the "
    "Telegram showcase: a percent of the cost or a fixed sum per unit.",
    (SetMarkup, Changed), Reversibility.REVERSIBLE,
)  # fmt: skip
INVENTORY_TOOLS: Final = (
    GOODS,
    EDIT,
    ADD,
    REMOVE,
    MARKUP,
    CATEGORIES,
    CATEGORY,
    DELETE_CATEGORY,
    TAXONOMY,
)
