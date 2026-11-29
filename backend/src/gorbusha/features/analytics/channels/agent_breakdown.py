"""Leo's `analytics.breakdown`: the shapes behind the dashboard's numbers (G8.7).

One read of the same daily projection as `analytics.summary`, exploded into the series the
dashboard draws and the leaders it lists: days, statuses, products, categories and the other
side of the market. The account comes from the thread, never from the model.
"""

from datetime import date, timedelta
from decimal import Decimal
from typing import Final, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from gorbusha.core.agent_tools.bindings import ReadTool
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
from gorbusha.features.analytics.channels.agent_charts import chart
from gorbusha.features.analytics.domain.windows import StorePeriod, SupplierPeriod
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountKind

TOOLSET: Final = "analytics"
BUDGET: Final = 4_500
Period = Literal["day", "week", "month", "quarter", "year"]


class Strict(BaseModel):
    model_config = {"extra": "forbid"}


class BreakdownArgs(Strict):
    period: Period = Field(
        default="month", description="The window: a day, week, month, quarter or year."
    )


class SeriesPoint(BaseModel):
    day: date = Field(description="The day (or the first day of a month) of the point.")
    amount: Decimal = Field(description="Revenue for a supplier, purchases for a store.")


class Leader(BaseModel):
    name: str = Field(description="The product, category or counterparty.")
    amount: Decimal = Field(description="Money this leader brought in the window.")
    quantity: int | None = Field(description="Units, when the projection knows them.")
    orders: int | None = Field(description="Orders, when the projection knows them.")


class StatusRow(BaseModel):
    status: str = Field(description="The order status.")
    count: int = Field(description="Orders in that status.")
    amount: Decimal = Field(description="Their money in the window.")


class BreakdownOutput(BaseModel):
    period: str = Field(description="The window these numbers cover.")
    points: list[SeriesPoint] = Field(description="The window's series, oldest first.")
    products: list[Leader] = Field(description="Top products by money.")
    categories: list[Leader] = Field(description="Top categories by money.")
    counterparties: list[Leader] = Field(
        description="Top stores for a supplier, top suppliers for a store."
    )
    statuses: list[StatusRow] = Field(description="Orders by status.")


BREAKDOWN: Final = ToolSpec(
    name="analytics.breakdown",
    toolset=TOOLSET,
    description=(
        "Read the dashboard's detail for a day, week, month, quarter or year: the daily series, "
        "the top products and categories, the top stores or suppliers, and orders by status. "
        "Use it to find what drives revenue, what is growing and where margin comes from."
    ),
    input=BreakdownArgs,
    output=BreakdownOutput,
    effect=ToolEffect.READ,
    result_budget=BUDGET,
    timeout=timedelta(seconds=5),
)


async def _kind(
    transactions: HomeTransactions, ports: PortDirectory, home: Home, org: UUID
) -> AccountKind | None:
    async with transactions.begin(TenancyScope(home, org_id=org), read_only=True) as session:
        facts = await ports.get(ACCOUNT_READER).account(session, org)
    return None if facts is None else facts.kind


def _leaders(items: tuple[dict[str, object], ...]) -> list[Leader]:
    found: list[Leader] = []
    for item in items[:20]:
        name = str(item.get("name") or item.get("key") or item.get("id") or "")
        amount = Decimal(str(item.get("amount", 0)))
        quantity = item.get("quantity")
        orders = item.get("orders")
        found.append(
            Leader(
                name=name,
                amount=amount,
                quantity=None if quantity is None else int(str(quantity)),
                orders=None if orders is None else int(str(orders)),
            )
        )
    return found


def breakdown_tool(
    transactions: HomeTransactions, ports: PortDirectory, business: BusinessCalendar
) -> ReadTool[BreakdownArgs, BreakdownOutput]:
    supplier = SupplierDashboardReads(transactions, business)
    store = StoreDashboardReads(transactions, business)

    async def breakdown(
        arguments: BreakdownArgs, context: ToolContext
    ) -> ToolResult[BreakdownOutput]:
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
            drawn = chart(
                f"analytics.breakdown:{arguments.period}:supplier",
                "Динамика выручки",
                ("line", "day", (("amount", "Выручка"),)),
                [
                    {"day": point.day.isoformat(), "amount": float(point.amount)}
                    for point in own.points
                ],
            )
            return ToolResult(
                BreakdownOutput(
                    period=arguments.period,
                    points=[
                        SeriesPoint(day=point.day, amount=point.amount) for point in own.points
                    ],
                    products=_leaders(own.top_products),
                    categories=_leaders(own.top_categories),
                    counterparties=_leaders(own.top_stores),
                    statuses=[
                        StatusRow(status=row.key, count=row.count, amount=row.amount)
                        for row in own.statuses
                    ],
                ),
                artifacts=drawn,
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
            drawn = chart(
                f"analytics.breakdown:{arguments.period}:store",
                "Динамика закупок",
                ("line", "day", (("amount", "Закупки"),)),
                [
                    {"day": point.day.isoformat(), "amount": float(point.amount)}
                    for point in shop.points
                ],
            )
            return ToolResult(
                BreakdownOutput(
                    period=arguments.period,
                    points=[
                        SeriesPoint(day=point.day, amount=point.amount) for point in shop.points
                    ],
                    products=[],
                    categories=_leaders(shop.categories),
                    counterparties=_leaders(shop.top_suppliers),
                    statuses=[],
                ),
                artifacts=drawn,
            )
        return ToolResult.failed(ToolErrorCode.NOT_FOUND)

    return ReadTool(BREAKDOWN, breakdown)
