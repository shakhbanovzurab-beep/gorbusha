"""Leo's `inventory` category tools as the model sees them (ADR 0098 package 4).

The store's categories and the goods filed into them: listing every category with its parent
and goods count, creating, nesting, renaming, moving goods, marking up, setting stock or deleting
categories. A category edit is reversible and Leo makes it itself in a clean run; deleting waits
for the person's card.
"""

from datetime import timedelta
from decimal import Decimal
from typing import Final, Literal

from pydantic import BaseModel, Field, model_validator

from gorbusha.core.agent_tools.bulk import BulkResult
from gorbusha.core.agent_tools.spec import Reversibility, ToolEffect, ToolSpec
from gorbusha.features.inventory.channels.agent_category_bulk_words import (
    DELETE_CATEGORIES_WORDING,
)
from gorbusha.features.inventory.channels.agent_category_words import (
    CATEGORY_WORDING,
    DELETE_WORDING,
)

TOOLSET: Final = "inventory"


class Strict(BaseModel):
    """Arguments the model sends: a field the schema lacks is refused."""

    model_config = {"extra": "forbid"}


class ListCategories(Strict):
    """No arguments: lists every category of the store's goods."""


class CategorySummary(BaseModel):
    """One category, its parent and how many goods its subtree holds."""

    name: str = Field(description="The category name.")
    parent: str | None = Field(
        description="The parent category name, or null for a top-level category."
    )
    goods: int = Field(
        description="How many goods are in this category and all of its subcategories."
    )


class Categories(BaseModel):
    """All categories of the store's own goods."""

    categories: list[CategorySummary] = Field(
        description="Every category, including empty ones, sorted by name, with its parent."
    )
    uncategorized: int = Field(description="How many goods have no category.")
    total: int = Field(description="How many goods the store has in total.")


class CategoryArgs(Strict):
    """One category action: create, rename, reparent, move goods, markup or stock."""

    action: Literal["create", "rename", "reparent", "move", "markup", "stock"] = Field(
        description="The action to perform."
    )
    name: str = Field(
        min_length=1,
        max_length=120,
        description="For create, the new category name; for other actions, the category to change.",
    )
    new_name: str | None = Field(
        default=None, max_length=120, description="New name, for rename only."
    )
    parent: str | None = Field(
        default=None,
        max_length=120,
        description=(
            "Parent category name, for create and reparent only; an empty string means the "
            "top level."
        ),
    )
    destination: str | None = Field(
        default=None,
        max_length=120,
        description="Target category, for move only; an empty string moves goods to uncategorized.",
    )
    markup_percent: Decimal | None = Field(
        default=None,
        ge=0,
        le=10_000,
        description="Markup over purchase price, for markup only.",
    )
    stock: int | None = Field(
        default=None,
        ge=0,
        le=999_999,
        description="New units on hand for every good, for stock only.",
    )


class CategoryChanged(BaseModel):
    """What a category action did."""

    action: str = Field(description="The action that ran.")
    name: str = Field(description="Resulting or target category; empty for uncategorized.")
    goods: int = Field(description="How many goods changed.")
    changed: bool = Field(
        default=True, description="True when the category operation actually changed data."
    )


class DeleteCategory(Strict):
    """One category by name, or a list of categories deleted together."""

    name: str | None = Field(
        default=None, min_length=1, max_length=120, description="The one category name to delete."
    )
    names: list[str] | None = Field(
        default=None,
        min_length=1,
        max_length=200,
        description=(
            "Category names to delete in one bulk operation, each with its subcategories; "
            "use this instead of name for more than one category."
        ),
    )

    @model_validator(mode="after")
    def one_form(self) -> DeleteCategory:
        """Either one name or a names array, never both, never neither."""
        if (self.name is None) == (self.names is None):
            message = "give either name or names"
            raise ValueError(message)
        return self


class CategoryDeleted(BulkResult):
    """What deleting one or many categories did, with one result per category."""

    name: str = Field(description="The deleted category; empty for a bulk operation.")
    goods: int = Field(description="How many goods moved to uncategorized in total.")
    changed: bool = Field(
        default=True, description="True when at least one category was actually deleted."
    )


CATEGORIES: Final = ToolSpec(
    name="inventory.categories",
    toolset=TOOLSET,
    description=(
        "List every category of the store's own goods, including empty ones, with its parent, "
        "how many goods its subtree holds, how many goods have no category and the total "
        "goods. Read this before creating categories so existing names are reused, and use "
        "inventory.products with category or an empty category to see a category's goods. "
        "There is no read limit; list it again whenever you need the full tree."
    ),
    input=ListCategories,
    output=Categories,
    effect=ToolEffect.READ,
    result_budget=12_000,
    timeout=timedelta(seconds=10),
)
CATEGORY: Final = ToolSpec(
    name="inventory.edit_category",
    toolset=TOOLSET,
    description=(
        "Create, rename, reparent, move, set markup or set stock for one of a store's "
        "product categories. create adds a category (an existing name is returned, no "
        "duplicate); an empty parent puts it at the top level, and any number of top-level "
        "categories is allowed. reparent moves a category and keeps its subcategories, "
        "including back to the top level with an empty parent. rename changes a category "
        "and every good filed into it. move moves every good from the category to "
        "destination, or to uncategorized when destination is empty. markup sets every "
        "good's retail price from its purchase price; stock sets every good's units on "
        "hand. Call it again for another category; there is no call limit. Changes can be "
        "undone, so Leo makes them itself in a clean run."
    ),
    input=CategoryArgs,
    output=CategoryChanged,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.REVERSIBLE,
    invalidates=("inventory",),
    result_budget=500,
    timeout=timedelta(seconds=60),
    previews=(CATEGORY_WORDING,),
    changed_field="changed",
    step_detail="action",
)
DELETE_CATEGORY: Final = ToolSpec(
    name="inventory.delete_category",
    toolset=TOOLSET,
    description=(
        "Delete one store product category with name, or many with names in one bulk "
        "operation. Deleting a category also deletes every subcategory inside it and moves "
        "all their goods to uncategorized; to delete only a parent category and keep its "
        "subcategories, first reparent them with inventory.edit_category. One card covers "
        "the whole batch; the answer lists every category's outcome. This cannot be undone."
    ),
    input=DeleteCategory,
    output=CategoryDeleted,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.IRREVERSIBLE,
    invalidates=("inventory",),
    result_budget=2_000,
    timeout=timedelta(seconds=60),
    previews=(DELETE_WORDING, DELETE_CATEGORIES_WORDING),
    changed_field="changed",
    step_detail="name",
)
