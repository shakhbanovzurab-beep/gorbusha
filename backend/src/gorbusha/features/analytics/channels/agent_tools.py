"""Leo's `analytics` toolset: the account's numbers (G8.7).

The summary reads the headline figures of the thread's account over a period and the equal one
before it; the query answers everything else. The account comes from the thread, never from
the model, so one account's numbers never reach another's conversation.
"""

from datetime import date, timedelta
from decimal import Decimal
from typing import Final, Literal

from pydantic import BaseModel, Field

from gorbusha.core.agent_tools.bindings import AgentTool, ReadTool
from gorbusha.core.agent_tools.client import DASHBOARD
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.agent_tools.spec import ToolEffect, ToolSpec
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.business_calendar import BusinessCalendar
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.analytics.application.account_summary import (
    AccountSummary,
    Compared,
    SummaryPeriod,
    account_summary,
)
from gorbusha.features.analytics.channels.agent_account import account_kind
from gorbusha.features.analytics.channels.agent_data_chart import CHART, chart_tool
from gorbusha.features.analytics.channels.agent_query import GUIDE, QUERY, guide_tool, query_tool
from gorbusha.features.workspaces.contracts import AccountKind

TOOLSET: Final = "analytics"
BUDGET: Final = 3_000


class Strict(BaseModel):
    """Arguments the model sends: a field the schema lacks is refused."""

    model_config = {"extra": "forbid"}


class DashboardInput(Strict):
    """Which dashboard widgets to change, and how."""

    action: Literal["show", "hide", "toggle", "only", "reset"] = Field(
        description="What to do with the widgets."
    )
    widgets: list[
        Literal[
            "kpis",
            "stores",
            "categories",
            "products",
            "spend",
            "stats",
            "top_suppliers",
            "store_categories",
            "attention",
            "recent",
        ]
    ] = Field(
        default_factory=list,
        description=(
            "The widgets: supplier — kpis, stores, categories, products; store — spend, "
            "stats, top_suppliers, store_categories, attention, recent. Reset needs none."
        ),
    )


class DashboardOutput(BaseModel):
    """The widget change sent to the cabinet."""

    action: str = Field(description="The requested change.")
    widgets: list[str] = Field(description="The widgets it names.")


class SummaryArgs(Strict):
    """The window to read."""

    period: SummaryPeriod = Field(
        default="month",
        description="The window that ends today: a day, 7, 30 or 90 days, or a year.",
    )


class Figure(BaseModel):
    """One number of the window, compared."""

    value: Decimal = Field(description="The figure in the window.")
    previous: Decimal = Field(description="The same figure in the equal window before it.")
    delta_percent: float | None = Field(
        description="The change in percent; null when the window before had nothing."
    )


class SummaryOutput(BaseModel):
    """The account's headline numbers in one window; a figure of the other side is null."""

    start: date = Field(description="The window's first business day.")
    end: date = Field(description="Its last day, today.")
    previous_start: date = Field(description="The first day of the window before.")
    previous_end: date = Field(description="Its last day.")
    revenue: Figure = Field(
        description="A supplier's orders from stores, or a store's paid sales to its customers."
    )
    margin: Figure = Field(description="Revenue minus the cost of what was sold.")
    purchases: Figure | None = Field(description="What a store ordered from suppliers.")
    sales: Figure | None = Field(description="How many paid sales a store made.")
    average_sale: Figure | None = Field(description="A store's average paid sale.")
    orders: Figure = Field(
        description="Orders that are not cancelled: a supplier's received, a store's placed."
    )
    average_order: Figure = Field(description="Money per such order.")
    all_time_orders_by_status: dict[str, int] = Field(
        description="Every order of the account by its status now, whatever the period."
    )
    open_drafts: int | None = Field(description="A store's baskets not sent yet.")
    products: int | None = Field(
        description="Positions in a supplier's catalogue: one per country and SKU of a product."
    )
    out_of_stock: int | None = Field(description="Those of them with no stock.")


READ_SUMMARY: Final = ToolSpec(
    name="analytics.summary",
    toolset=TOOLSET,
    description=(
        "Read the account's headline numbers for a day, week, month, quarter or year with the "
        "equal window before and the change: revenue, margin, orders, average order, a store's "
        "purchases and sales; and all its orders by status now. One call answers how the "
        "business is doing; by product, partner, channel or day use analytics.query."
    ),
    input=SummaryArgs,
    output=SummaryOutput,
    effect=ToolEffect.READ,
    result_budget=BUDGET,
    timeout=timedelta(seconds=5),
)

DASHBOARD_TOOL: Final = ToolSpec(
    name=DASHBOARD,
    toolset=TOOLSET,
    description=(
        "Show, hide, toggle, keep only or reset widgets of the person's dashboard; the cabinet "
        "changes them at once."
    ),
    input=DashboardInput,
    output=DashboardOutput,
    effect=ToolEffect.CLIENT,
    result_budget=300,
    step_detail="action",
)
ANALYTICS_TOOLS: Final = (READ_SUMMARY, GUIDE, QUERY, CHART, DASHBOARD_TOOL)


def _figure(compared: Compared) -> Figure:
    return Figure(
        value=compared.value, previous=compared.previous, delta_percent=compared.delta_percent
    )


def _summary(found: AccountSummary, kind: AccountKind) -> SummaryOutput:
    """The figures in the words of the account's side of the market."""
    store, figures = kind is AccountKind.STORE, found.figures
    ordered = figures["purchases"] if store else figures["revenue"]
    return SummaryOutput(
        start=found.window.start,
        end=found.window.end,
        previous_start=found.window.previous_start,
        previous_end=found.window.previous_end,
        revenue=_figure(figures["revenue"]),
        margin=_figure(figures["margin"]),
        purchases=_figure(figures["purchases"]) if store else None,
        sales=_figure(figures["sales"]) if store else None,
        average_sale=_figure(figures["revenue"].over(figures["sales"])) if store else None,
        orders=_figure(figures["orders"]),
        average_order=_figure(ordered.over(figures["orders"])),
        all_time_orders_by_status=dict(found.statuses),
        open_drafts=found.open_drafts if store else None,
        products=None if store else found.products,
        out_of_stock=None if store else found.out_of_stock,
    )


def analytics_tools(
    transactions: Transactions,
    ports: PortDirectory,
    business: BusinessCalendar,
) -> tuple[AgentTool, ...]:
    """The bound reads of Leo's `analytics` toolset."""

    async def summary(arguments: SummaryArgs, context: ToolContext) -> ToolResult[SummaryOutput]:
        org = context.scope.org_id
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        kind = await account_kind(transactions, ports, org)
        if kind not in (AccountKind.STORE, AccountKind.SUPPLIER):
            return ToolResult.failed(ToolErrorCode.NOT_FOUND)
        found = await account_summary(transactions, business, (org, kind), arguments.period)
        return ToolResult(_summary(found, kind))

    async def dashboard(
        arguments: DashboardInput, context: ToolContext
    ) -> ToolResult[DashboardOutput]:
        del context
        if arguments.action != "reset" and not arguments.widgets:
            return ToolResult.failed(ToolErrorCode.INVALID_ARGUMENTS, fields="widgets")
        return ToolResult(DashboardOutput(action=arguments.action, widgets=list(arguments.widgets)))

    return (
        ReadTool(READ_SUMMARY, summary),
        guide_tool(transactions, ports),
        query_tool(transactions, ports, business),
        chart_tool(),
        ReadTool(DASHBOARD_TOOL, dashboard),
    )
