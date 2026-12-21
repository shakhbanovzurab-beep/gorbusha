"""Leo's `sales` toolset as the model sees it: report and status changes (G3.1)."""

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Final, Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from gorbusha.core.agent_tools.spec import Reversibility, ToolEffect, ToolSpec
from gorbusha.features.sales.channels import agent_words as words

TOOLSET: Final = "sales"
BUDGET: Final = 4_500
MAX_TARGETS: Final = 500
SaleStatusName = Literal["paid", "pending", "refunded"]


class Strict(BaseModel):
    model_config = {"extra": "forbid"}


class SalesArgs(Strict):
    days: int = Field(default=30, ge=1, le=365, description="How many days back to read.")
    query: str | None = Field(
        default=None, max_length=120, description="Words of a sale number, customer or product."
    )
    channel: Literal["telegram", "site", "retail", "api", "manual"] | None = Field(
        default=None, description="Only sales of this channel; null for every channel."
    )
    status: SaleStatusName | None = Field(
        default=None, description="Only sales in this status; null lists every status."
    )
    limit: int = Field(default=20, ge=1, le=100, description="How many sales to list.")
    cursor: str | None = Field(
        default=None, max_length=256, description="next_cursor from the previous page, or null."
    )


class SaleLine(BaseModel):
    name: str = Field(description="The product's name.")
    sku: str = Field(description="The product's SKU.")
    quantity: int = Field(description="Units sold.")
    price: Decimal = Field(description="The unit price.")
    cost: Decimal = Field(description="The unit cost.")


class SaleItem(BaseModel):
    id: UUID = Field(description="The sale's id, for changing its status.")
    number: str = Field(description="The sale's number.")
    channel: str = Field(description="Where it happened.")
    status: str = Field(description="Its status: paid, pending or refunded.")
    customer: str = Field(description="The customer.")
    total: Decimal = Field(description="What the customer paid.")
    cost: Decimal = Field(description="What the goods cost.")
    margin: Decimal = Field(description="Money left after cost.")
    occurred_at: datetime = Field(description="When it happened.")
    items: list[SaleLine] = Field(description="Its lines.")


class SalesOutput(BaseModel):
    revenue: Decimal = Field(description="Paid sales' money in the period.")
    average: Decimal = Field(description="The average paid sale.")
    margin: Decimal = Field(description="Money left after cost in the period.")
    paid: int = Field(description="Paid sales in the period.")
    pending: int = Field(description="Sales still waiting for payment.")
    refunded: int = Field(description="Refunded sales.")
    telegram_share: float = Field(description="The share of revenue from Telegram.")
    sales: list[SaleItem] = Field(description="The newest sales, with their lines.")
    next_cursor: str | None = Field(
        description="Pass as cursor for the next page; null at the last page."
    )


class ChangeSaleStatus(Strict):
    """Sales to move to a new status: by ids, by current status, or every sale."""

    sale_ids: list[UUID] | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_TARGETS,
        description="Sale ids from sales.report; omit when from_status or all is used.",
    )
    from_status: SaleStatusName | None = Field(
        default=None,
        description="Change every sale currently in this status; omit sale_ids and all.",
    )
    all: bool = Field(
        default=False,
        description="Change every sale of the store; omit sale_ids and from_status.",
    )
    status: SaleStatusName = Field(description="The new status: paid, pending or refunded.")
    reason: str = Field(
        default="",
        max_length=300,
        description="Refund reason; required for refunded, ignored for other statuses.",
    )

    @model_validator(mode="after")
    def one_selector(self) -> ChangeSaleStatus:
        """Exactly one of sale_ids, from_status or all selects the sales."""
        chosen = int(self.sale_ids is not None) + int(self.from_status is not None) + int(self.all)
        if chosen != 1:
            message = "give exactly one of sale_ids, from_status or all"
            raise ValueError(message)
        return self


class SaleStatusOut(BaseModel):
    """What a sale status change did."""

    status: str = Field(description="The status the sales now have.")
    updated: int = Field(description="Sales whose status changed.")
    unchanged: int = Field(description="Selected sales already in that status.")
    changed: bool = Field(description="True when at least one sale changed.")


SALES: Final = ToolSpec(
    name="sales.report",
    toolset=TOOLSET,
    description=(
        "Read the store's sales for the last days: revenue, average check, margin, paid and "
        "pending counts, the Telegram share and sales with their ids, lines, statuses and costs, "
        "keyset-paged with next_cursor. Filter by status or channel. Use it for questions "
        "about sales, demand, profitable products and before changing a sale status."
    ),
    input=SalesArgs,
    output=SalesOutput,
    effect=ToolEffect.READ,
    result_budget=BUDGET,
    timeout=timedelta(seconds=5),
)
CHANGE_STATUS: Final = ToolSpec(
    name="sales.change_status",
    toolset=TOOLSET,
    description=(
        "Change the status of the store's sales to paid, pending or refunded; refunded needs "
        "a reason. Select them by ids from sales.report, by their current status with "
        "from_status, or all=true for every sale — exactly one selector. At most 500 sales per "
        "call. Revenue, margin, stock and the daily projection follow the new status."
    ),
    input=ChangeSaleStatus,
    output=SaleStatusOut,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.REVERSIBLE,
    invalidates=("sales", "analytics", "inventory"),
    result_budget=800,
    timeout=timedelta(seconds=15),
    previews=(words.SALE_STATUS,),
    changed_field="changed",
)
SALES_TOOLS: Final = (SALES, CHANGE_STATUS)
