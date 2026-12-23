"""The arguments of one change for every good that fits: which goods, and what they become."""

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class GoodsRule(BaseModel):
    """Filters that must all hold, and one change for every good that fits them."""

    model_config = {"extra": "forbid"}

    everything: bool = Field(
        default=False, description="Every good of the store; then give no filter."
    )
    categories: list[str] = Field(
        default_factory=list,
        max_length=50,
        description="Any of these categories, subcategories included.",
    )
    suppliers: list[str] = Field(
        default_factory=list, max_length=50, description="Any of these suppliers."
    )
    words: list[str] = Field(
        default_factory=list,
        max_length=10,
        description="All of these stand in the SKU or name.",
    )
    stock: Literal["all", "in", "out", "negative"] = Field(
        default="all", description="Stock state."
    )
    except_skus: list[str] = Field(
        default_factory=list, max_length=200, description="SKUs to leave alone."
    )
    price_percent: Decimal | None = Field(
        default=None,
        gt=-100,
        le=1_000,
        description="Change the retail price by this percent; -5 lowers it.",
    )
    price_amount: Decimal | None = Field(
        default=None,
        ge=-10_000_000,
        le=10_000_000,
        description="Change the retail price by this sum; -500 lowers it.",
    )
    over_cost_percent: Decimal | None = Field(
        default=None,
        gt=-100,
        le=10_000,
        description="Set the retail price to the unit cost plus this percent.",
    )
    round_to: Literal[1, 10, 50, 100, 500, 1_000] | None = Field(
        default=None,
        description="Round new prices to this step, only if the person asked.",
    )
    category: str | None = Field(
        default=None,
        max_length=120,
        description="New category; empty means uncategorized.",
    )

    @property
    def filtered(self) -> bool:
        """Whether any filter narrows the goods."""
        return bool(self.categories or self.suppliers or self.words or self.stock != "all")

    @model_validator(mode="after")
    def one_clear_change(self) -> GoodsRule:
        """Goods are named on purpose, and at most one price rule is given."""
        prices = [self.price_percent, self.price_amount, self.over_cost_percent]
        given = sum(value is not None for value in prices)
        if self.everything == self.filtered:
            message = "give filters, or everything=true and no filters"
            raise ValueError(message)
        if given > 1:
            message = "give one of price_percent, price_amount and over_cost_percent"
            raise ValueError(message)
        if not given and self.category is None:
            message = "give a price change or a category"
            raise ValueError(message)
        return self
