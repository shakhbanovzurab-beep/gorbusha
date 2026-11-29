"""Leo's `sales` toolset: the store's sales and their margin (G3.1).

One read of the account's sale records with their totals: revenue, average check, margin,
the channel split and the lines of each sale. The account comes from the thread, so one
store never reads another's sales.
"""

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Final, Literal

from pydantic import BaseModel, Field

from gorbusha.core.agent_tools.bindings import ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.agent_tools.spec import ToolEffect, ToolSpec
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.features.sales.application.reads import SalesQuery, SalesReads

TOOLSET: Final = "sales"
BUDGET: Final = 4_500


class Strict(BaseModel):
    model_config = {"extra": "forbid"}


class SalesArgs(Strict):
    days: int = Field(default=30, ge=1, le=365, description="How many days back to read.")
    query: str | None = Field(
        default=None, max_length=120, description="Words of a sale number, customer or product."
    )
    channel: Literal["telegram", "site", "retail", "api"] | None = Field(
        default=None, description="Only sales of this channel; null for every channel."
    )
    limit: int = Field(default=10, ge=1, le=30, description="How many sales to list.")


class SaleLine(BaseModel):
    name: str = Field(description="The product's name.")
    sku: str = Field(description="The product's SKU.")
    quantity: int = Field(description="Units sold.")
    price: Decimal = Field(description="The unit price.")
    cost: Decimal = Field(description="The unit cost.")


class SaleItem(BaseModel):
    number: str = Field(description="The sale's number.")
    channel: str = Field(description="Where it happened.")
    status: str = Field(description="Its status.")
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


SALES: Final = ToolSpec(
    name="sales.report",
    toolset=TOOLSET,
    description=(
        "Read the store's sales for the last days: revenue, average check, margin, paid and "
        "pending counts, the Telegram share and the newest sales with their lines and costs. "
        "Use it for questions about sales, demand, profitable products and the money left."
    ),
    input=SalesArgs,
    output=SalesOutput,
    effect=ToolEffect.READ,
    result_budget=BUDGET,
    timeout=timedelta(seconds=5),
)
SALES_TOOLS: Final = (SALES,)


def sales_tools(
    transactions: HomeTransactions,
) -> tuple[ReadTool[SalesArgs, SalesOutput], ...]:
    reads = SalesReads(transactions)

    async def report(arguments: SalesArgs, context: ToolContext) -> ToolResult[SalesOutput]:
        org = context.scope.org_id
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        found = await reads.page(
            context.scope.home,
            org,
            SalesQuery(
                period=arguments.days,
                channel=arguments.channel,
                query=arguments.query,
                limit=arguments.limit,
            ),
        )
        return ToolResult(
            SalesOutput(
                revenue=found.totals.revenue,
                average=found.totals.average,
                margin=found.totals.margin,
                paid=found.totals.paid_count,
                pending=found.totals.pending_count,
                refunded=found.totals.refunded_count,
                telegram_share=found.totals.telegram_share,
                sales=[
                    SaleItem(
                        number=sale.number,
                        channel=sale.channel,
                        status=sale.status,
                        customer=sale.customer,
                        total=sale.total,
                        cost=sale.cost,
                        margin=sale.margin,
                        occurred_at=sale.occurred_at,
                        items=[
                            SaleLine(
                                name=item.name,
                                sku=item.sku,
                                quantity=item.quantity,
                                price=item.price,
                                cost=item.cost,
                            )
                            for item in sale.items
                        ],
                    )
                    for sale in found.items
                ],
            )
        )

    return (ReadTool(SALES, report),)
