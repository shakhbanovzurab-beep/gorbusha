"""Leo's `analytics` toolset: the account's numbers (G8.7).

One read of the thread account's dashboard — a supplier's revenue and margin, or a store's
purchases and attention — for a week, a month or a quarter. The account comes from the
thread, never from the model, so one account's numbers never reach another's conversation.
"""

from datetime import timedelta
from decimal import Decimal
from typing import Final, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from gorbusha.core.agent_tools.bindings import AgentTool, ReadTool
from gorbusha.core.agent_tools.client import DASHBOARD
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.agent_tools.spec import ToolEffect, ToolSpec
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.business_calendar import BusinessCalendar
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.analytics.application.store import StoreDashboardReads
from gorbusha.features.analytics.application.supplier import SupplierDashboardReads
from gorbusha.features.analytics.channels.agent_breakdown import BREAKDOWN, breakdown_tool
from gorbusha.features.analytics.channels.agent_data_chart import CHART, chart_tool
from gorbusha.features.analytics.channels.agent_query import GUIDE, QUERY, guide, query_tool
from gorbusha.features.analytics.domain.windows import StorePeriod, SupplierPeriod
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountKind

TOOLSET: Final = "analytics"
BUDGET: Final = 3_000
Period = Literal["day", "week", "month", "quarter", "year"]


class Strict(BaseModel):
    """Arguments the model sends: a field the schema lacks is refused."""

    model_config = {"extra": "forbid"}


class DashboardInput(Strict):
    """Which dashboard widgets to change, and how."""

    action: Literal["show", "hide", "toggle", "only", "reset"] = Field(
        description="show, hide, toggle, only or reset the chosen widgets."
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


class AccountSummary(Strict):
    """The window to read."""

    period: Period = Field(
        default="month", description="The window: a day, week, month, quarter or year."
    )


class SummaryOutput(BaseModel):
    """The account's dashboard in one window."""

    period: str = Field(description="The window these numbers cover.")
    revenue: Decimal = Field(description="Orders' money in the window.")
    previous: Decimal = Field(description="The same figure for the window before it.")
    delta_percent: float | None = Field(description="Change against the previous window.")
    orders: int | None = Field(description="Orders in the window, for a supplier.")
    active_orders: int | None = Field(description="Orders still on their way, for a store.")
    shipped_orders: int | None = Field(description="Orders shipped, for a store.")
    average_order: Decimal = Field(description="Average order value in the window.")
    margin: Decimal | None = Field(description="Margin in the window, for a supplier.")
    products: int | None = Field(description="Products in the catalogue, for a supplier.")
    out_of_stock: int | None = Field(description="Products out of stock.")
    suppliers: int | None = Field(description="Suppliers the store bought from.")


READ_SUMMARY: Final = ToolSpec(
    name="analytics.summary",
    toolset=TOOLSET,
    description=(
        "Read the account's dashboard for a day, week, month, quarter or year: revenue or "
        "purchases, the previous window and the change, orders, average order and what needs "
        "attention. "
        "Use it for questions about sales, spending, growth and the account's numbers."
    ),
    input=AccountSummary,
    output=SummaryOutput,
    effect=ToolEffect.READ,
    result_budget=BUDGET,
    timeout=timedelta(seconds=5),
)

DASHBOARD_TOOL: Final = ToolSpec(
    name=DASHBOARD,
    toolset=TOOLSET,
    description=(
        "Show, hide, toggle, keep only or reset the widgets of the dashboard: supplier — kpis, "
        "stores, categories, products; store — spend, stats, top_suppliers, store_categories, "
        "attention, recent. The cabinet changes them at once."
    ),
    input=DashboardInput,
    output=DashboardOutput,
    effect=ToolEffect.CLIENT,
    result_budget=300,
    step_detail="action",
)
ANALYTICS_TOOLS: Final = (READ_SUMMARY, BREAKDOWN, GUIDE, QUERY, CHART, DASHBOARD_TOOL)


async def _kind(
    transactions: HomeTransactions, ports: PortDirectory, home: Home, org: UUID
) -> AccountKind | None:
    """The account's side of the market, or None when it is not an account."""
    async with transactions.begin(TenancyScope(home, org_id=org), read_only=True) as session:
        facts = await ports.get(ACCOUNT_READER).account(session, org)
    return None if facts is None else facts.kind


async def _summary(  # noqa: PLR0913, PLR0917 — the tool's two sides
    arguments: AccountSummary,
    context: ToolContext,
    transactions: HomeTransactions,
    ports: PortDirectory,
    supplier: SupplierDashboardReads,
    store: StoreDashboardReads,
) -> ToolResult[SummaryOutput]:
    org = context.scope.org_id
    if org is None:
        return ToolResult.failed(ToolErrorCode.FORBIDDEN)
    kind = await _kind(transactions, ports, context.scope.home, org)
    if kind is AccountKind.SUPPLIER:
        period = {
            "day": SupplierPeriod.DAY,
            "week": SupplierPeriod.WEEK,
            "month": SupplierPeriod.MONTH,
            "quarter": SupplierPeriod.MONTH,
            "year": SupplierPeriod.YEAR,
        }[arguments.period]
        own = await supplier.read(context.scope.home, org, period)
        return ToolResult(
            SummaryOutput(
                period=arguments.period,
                revenue=own.total,
                previous=own.previous,
                delta_percent=own.delta,
                orders=own.orders,
                active_orders=None,
                shipped_orders=None,
                average_order=own.average_order,
                margin=own.margin,
                products=own.catalogue.products,
                out_of_stock=own.catalogue.out_of_stock,
                suppliers=None,
            )
        )
    if kind is AccountKind.STORE:
        window = {
            "day": StorePeriod.DAY,
            "week": StorePeriod.WEEK,
            "month": StorePeriod.MONTH,
            "quarter": StorePeriod.QUARTER,
            "year": StorePeriod.YEAR,
        }[arguments.period]
        shop = await store.read(context.scope.home, org, window)
        return ToolResult(
            SummaryOutput(
                period=arguments.period,
                revenue=shop.total,
                previous=shop.previous,
                delta_percent=shop.delta,
                orders=None,
                active_orders=shop.active_orders,
                shipped_orders=shop.shipped_orders,
                average_order=shop.average_order,
                margin=None,
                products=None,
                out_of_stock=shop.out_of_stock,
                suppliers=shop.suppliers,
            )
        )
    return ToolResult.failed(ToolErrorCode.NOT_FOUND)


def analytics_tools(
    transactions: HomeTransactions,
    ports: PortDirectory,
    business: BusinessCalendar,
) -> tuple[AgentTool, ...]:
    """The bound dashboard read of Leo's `analytics` toolset."""
    supplier = SupplierDashboardReads(transactions, business)
    store = StoreDashboardReads(transactions, business)

    async def summary(arguments: AccountSummary, context: ToolContext) -> ToolResult[SummaryOutput]:
        return await _summary(arguments, context, transactions, ports, supplier, store)

    async def dashboard(
        arguments: DashboardInput, context: ToolContext
    ) -> ToolResult[DashboardOutput]:
        del context
        if arguments.action != "reset" and not arguments.widgets:
            return ToolResult.failed(ToolErrorCode.INVALID_ARGUMENTS, fields="widgets")
        return ToolResult(DashboardOutput(action=arguments.action, widgets=list(arguments.widgets)))

    return (
        ReadTool(READ_SUMMARY, summary),
        breakdown_tool(transactions, ports, business),
        ReadTool(GUIDE, guide),
        query_tool(transactions),
        chart_tool(),
        ReadTool(DASHBOARD_TOOL, dashboard),
    )
