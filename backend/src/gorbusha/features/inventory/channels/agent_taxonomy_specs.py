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
        description=(
            "Exactly three category names: top level, middle level, leaf. The three names "
            "must differ and every category name must be unique across the whole tree."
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
        min_length=3,
        max_length=3,
        description=(
            "Exactly three category names: top level, middle level, leaf. The three names "
            "must differ and every category name must be unique across the whole tree."
        ),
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
    goods_assigned: int = Field(
        description="Visible goods filed into a three-level leaf category after this call."
    )
    unmatched_count: int = Field(
        description="Visible goods still not filed into a three-level leaf category."
    )
    unmatched_text: str = Field(
        description="SKU<TAB>name lines of still-unfiled goods (capped); empty when all filed."
    )
    verified: bool = Field(
        description="True when every visible good is filed into a three-level leaf category."
    )
    changed: bool = Field(
        default=True,
        description="True when this call created categories or changed a good's category.",
    )


TAXONOMY: Final = ToolSpec(
    name="inventory.build_taxonomy",
    toolset=TOOLSET,
    description=(
        "Build the store's category tree and file visible goods in one server-side action. "
        "Read goods once with inventory.products(view='compact'); do not load supplier catalog "
        "tools for My products. Pass ordered rules (keyword in SKU/name -> path) and optional "
        "exact-SKU overrides. Use ONE shared top category, brands as middle level and product "
        "lines as leaves (e.g. Electronics > Apple > iPhone and Electronics > Apple > "
        "MacBook Air): category names are globally unique in the store, each name has one "
        "parent, and the three names in a path differ. Existing filed goods stay filed: if "
        "verified=false, use unmatched_text (only unfiled goods) to add rules/overrides in "
        "another call. Up to 200 rules and 500 overrides. Use this instead of many "
        "edit_category/edit calls; on an error, fix every listed category path problem before "
        "calling again. When verified=true the taxonomy task is complete: answer the person "
        "now and do not keep editing categories or goods."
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
