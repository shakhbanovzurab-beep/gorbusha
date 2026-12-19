"""Leo's server-side taxonomy builder: create a three-level tree and file every good by rules."""

from datetime import timedelta
from typing import Final

from pydantic import BaseModel, Field

from gorbusha.core.agent_tools.spec import Reversibility, ToolEffect, ToolSpec
from gorbusha.features.inventory.channels.agent_taxonomy_words import TAXONOMY_WORDING

TOOLSET: Final = "inventory"


class Strict(BaseModel):
    """Arguments the model sends: a field the schema lacks is refused."""

    model_config = {"extra": "forbid"}


class TaxonomyRule(Strict):
    """One ordered classification rule: any keyword in the SKU or name picks its leaf."""

    path: list[str] = Field(
        min_length=3,
        max_length=3,
        description="Exactly three category names: top level, middle level, leaf.",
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
        min_length=3,
        max_length=3,
        description="Exactly three category names: top level, middle level, leaf.",
    )


class BuildTaxonomy(Strict):
    """Build a three-level category tree and assign every visible good in one server action."""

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
    goods_assigned: int = Field(description="Goods filed into a leaf category.")
    unmatched_count: int = Field(description="Goods not matched by any rule or override.")
    unmatched_text: str = Field(
        description="SKU<TAB>name lines of unmatched goods (capped); empty when all matched."
    )
    verified: bool = Field(
        description="True when every visible good is filed into a three-level leaf category."
    )


TAXONOMY: Final = ToolSpec(
    name="inventory.build_taxonomy",
    toolset=TOOLSET,
    description=(
        "Build the store's category tree and file all visible goods in one server-side action. "
        "Read all goods once with inventory.products(view='compact'), design a logical tree of "
        "exactly three levels (top, middle, leaf), and pass ordered rules (any keyword in SKU "
        "or name -> path) plus optional exact-SKU overrides. The server creates missing "
        "categories, assigns every matched good, and returns counts and unmatched goods to "
        "refine with a second call. All category names in the tree must be unique. Use this "
        "instead of many inventory.edit_category or inventory.edit calls."
    ),
    input=BuildTaxonomy,
    output=TaxonomyBuilt,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.REVERSIBLE,
    invalidates=("inventory", "analytics"),
    result_budget=4_000,
    timeout=timedelta(seconds=60),
    previews=(TAXONOMY_WORDING,),
)
