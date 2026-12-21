"""Leo's server-side taxonomy builder: create a category tree and file every good by rules."""

from datetime import timedelta
from typing import Final

from pydantic import BaseModel, Field

from gorbusha.core.agent_tools.spec import Reversibility, ToolEffect, ToolSpec
from gorbusha.features.inventory.application.taxonomy_plan import MAX_DEPTH
from gorbusha.features.inventory.channels.agent_taxonomy_words import TAXONOMY_WORDING

TOOLSET: Final = "inventory"


class Strict(BaseModel):
    """Arguments the model sends: a field the schema lacks is refused."""

    model_config = {"extra": "forbid"}


class TaxonomyRule(Strict):
    """One ordered classification rule: any keyword in the SKU or name picks its leaf."""

    path: list[str] = Field(
        min_length=1,
        max_length=MAX_DEPTH,
        description=(
            "Category names from a top-level category to the leaf (1 to 10 names). Any "
            "number of top-level categories is allowed; names in a path must differ and "
            "every category name must have one parent across the whole store."
        ),
    )
    keywords: list[str] = Field(
        min_length=1,
        max_length=50,
        description=(
            "Case-insensitive words or phrases matched inside the good's SKU and name; the "
            "first matching rule wins. Put more specific rules first."
        ),
    )


class TaxonomyOverride(Strict):
    """An exact SKU placement that takes priority over every rule."""

    sku: str = Field(min_length=1, max_length=120, description="Exact SKU of the good.")
    path: list[str] = Field(
        min_length=1,
        max_length=MAX_DEPTH,
        description=(
            "Category names from a top-level category to the leaf (1 to 10 names). Any "
            "number of top-level categories is allowed; names in a path must differ and "
            "every category name must have one parent across the whole store."
        ),
    )


class BuildTaxonomy(Strict):
    """Build a category tree and assign every visible good in one server action."""

    rules: list[TaxonomyRule] = Field(
        min_length=1,
        max_length=200,
        description="Ordered classification rules; first matching rule wins.",
    )
    overrides: list[TaxonomyOverride] = Field(
        default_factory=list,
        max_length=500,
        description="Exact SKU placements overriding rules; use for exceptions.",
    )


class TaxonomyBuilt(BaseModel):
    """What the server's taxonomy action did and whether the whole assortment is filed."""

    categories_created: int = Field(description="New categories created.")
    categories_reused: int = Field(description="Existing categories reused.")
    goods_total: int = Field(description="Visible goods in My products.")
    goods_assigned: int = Field(
        description="Visible goods filed into a leaf category after this call."
    )
    unmatched_count: int = Field(description="Visible goods still not filed into a leaf category.")
    unmatched_text: str = Field(
        description="SKU<TAB>name lines of still-unfiled goods (capped); empty when all filed."
    )
    verified: bool = Field(
        description="True when every visible good is filed into a leaf category."
    )
    changed: bool = Field(
        default=True,
        description="True when this call created categories or changed a good's category.",
    )


TAXONOMY: Final = ToolSpec(
    name="inventory.build_taxonomy",
    toolset=TOOLSET,
    description=(
        "Build a store category tree and file visible goods in one server-side action. "
        "Read inventory.categories and inventory.products(view='compact') first (not catalog "
        "tools). Pass ordered rules (keyword in SKU/name -> path) and optional exact-SKU "
        "overrides. A path lists 1 to 10 category names from any top-level category to the "
        "leaf (e.g. Apple > iPhone > iPhone 17 Pro). Any number of top-level categories is "
        "allowed; follow the requested depth and reuse existing categories — never add a "
        "wrapper like Electronics unless asked. Category names are unique across the store, "
        "each name has one parent, and names in a path differ. Goods in a leaf stay filed; "
        "if verified=false, refine with more rules/overrides (up to 200 rules, 500 "
        "overrides). Use inventory.edit_category for conflicting parents. On an error, fix "
        "every listed path problem before retrying. When verified=true the task is complete: "
        "answer the person and stop editing."
    ),
    input=BuildTaxonomy,
    output=TaxonomyBuilt,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.REVERSIBLE,
    invalidates=("inventory", "analytics"),
    result_budget=4_000,
    timeout=timedelta(seconds=60),
    previews=(TAXONOMY_WORDING,),
    changed_field="changed",
    complete_field="verified",
)
