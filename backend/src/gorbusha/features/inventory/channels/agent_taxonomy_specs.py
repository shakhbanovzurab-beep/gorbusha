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
            "Category names from the top level to the leaf. Names in a path differ, and a "
            "category has one parent in the whole store."
        ),
    )
    keywords: list[str] = Field(
        min_length=1,
        max_length=50,
        description=(
            "Words or phrases found inside the good's SKU or name, in any case; one is enough."
        ),
    )


class TaxonomyOverride(Strict):
    """An exact SKU placement that takes priority over every rule."""

    sku: str = Field(min_length=1, max_length=120, description="Exact SKU of the good.")
    path: list[str] = Field(
        min_length=1,
        max_length=MAX_DEPTH,
        description="Category names from the top level to the leaf, as in a rule.",
    )


class BuildTaxonomy(Strict):
    """Build a category tree and assign every visible good in one server action."""

    rules: list[TaxonomyRule] = Field(
        min_length=1,
        max_length=200,
        description="In order: the first rule that matches a good files it.",
    )
    overrides: list[TaxonomyOverride] = Field(
        default_factory=list,
        max_length=500,
        description="Exceptions placed by exact SKU.",
    )


class OverlapFound(BaseModel):
    """Goods filed in one category while a rule of another category fits them too."""

    filed_in: str = Field(description="Where the first matching rule filed them.")
    also_fits: str = Field(description="The other category whose rule fits them.")
    goods: int = Field(description="How many goods.")
    examples: list[str] = Field(description="A few of them, as SKU and name.")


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
        description="True when every visible good is filed into a leaf category; it does not say "
        "that the category is the right one."
    )
    filed: dict[str, int] = Field(
        default_factory=dict, description="How many goods each leaf category now holds."
    )
    overlaps: list[OverlapFound] = Field(
        default_factory=list,
        description="Goods this call moved that rules of two categories fit, largest group first. "
        "Read the examples: where filed_in is wrong, call again with the right rule first.",
    )
    settled: bool = Field(
        default=False, description="True when verified and there is no overlap left to check."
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
        "overrides. The first matching rule wins, so what a good is goes before what it is for "
        "or whose it is: cases and chargers before phones, watches before brands. Any number of "
        "top-level categories is allowed; follow the requested depth and reuse existing "
        "categories — never add a wrapper like Electronics unless asked. Goods in a leaf stay "
        "filed unless a rule moves them. Then read the result: if verified=false, add rules for "
        "the unmatched goods; if overlaps show goods in the wrong category, call again with that "
        "rule first. When settled=true, or the overlaps are filed right, this part is done: do "
        "not edit further. Use inventory.edit_category for conflicting parents."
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
    complete_field="settled",
)
