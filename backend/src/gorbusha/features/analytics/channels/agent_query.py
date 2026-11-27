"""Leo's product-analytics tools: the handbook, one safe SQL query, and an optional chart.

The model chooses the question and the chart, never the account: the SQL runs in the
thread's account under row-level security. The handbook is part of the tool result, so the
model reads the same schema, metric rules and verified examples a human analyst would.
"""

import hashlib
from collections.abc import Mapping, Sequence
from datetime import timedelta
from importlib.resources import files
from typing import Final, Literal, cast

from pydantic import BaseModel, Field, JsonValue

from gorbusha.core.agent_tools.bindings import ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.agent_tools.sources import ArtifactRef
from gorbusha.core.agent_tools.spec import ToolEffect, ToolSpec
from gorbusha.core.db.sql_query import SqlRunner
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.features.analytics.channels.agent_charts import chart

TOOLSET: Final = "analytics"
QUERY_BUDGET: Final = 6_000
GUIDE_BUDGET: Final = 5_000
QUERY_ROWS: Final = 200
ANALYTICS_TABLES: Final = frozenset(
    {
        "orders",
        "order_items",
        "order_events",
        "order_drafts",
        "order_draft_items",
        "sales",
        "sale_items",
        "catalog_products",
        "product_offers",
        "vendors",
        "price_lists",
        "market_listings",
        "analytics_account_daily",
        "analytics_order_funnel",
        "analytics_catalog_health",
        "products",
    }
)
GUIDE_FILES: Final[Mapping[str, str]] = {
    "schema": "schema.md",
    "metrics": "metrics.md",
    "examples": "examples.sql",
}
GuideTopic = Literal["schema", "metrics", "examples"]


class Strict(BaseModel):
    """Arguments the model sends: a field the schema lacks is refused."""

    model_config = {"extra": "forbid"}


class ChartSeriesArgs(Strict):
    key: str = Field(min_length=1, max_length=40, description="A numeric result column.")
    label: str | None = Field(
        default=None, max_length=60, description="The series label in the answer's language."
    )


class ChartArgs(Strict):
    shape: Literal["bar", "line"] = Field(
        default="bar", description="A line for time, a bar for comparison."
    )
    x: str = Field(min_length=1, max_length=40, description="The x-axis result column.")
    series: list[ChartSeriesArgs] = Field(
        min_length=1, max_length=5, description="One to five numeric result columns."
    )
    title: str = Field(min_length=1, max_length=120, description="The chart title.")
    stacked: bool = Field(default=False, description="Stack the series instead of grouping.")


class QueryArgs(Strict):
    sql: str = Field(
        min_length=1,
        max_length=4_000,
        description=(
            "One read-only SELECT or WITH over the analytics schema. No comments, no "
            "semicolons, no writes. Aggregate and limit the result."
        ),
    )
    chart: ChartArgs | None = Field(
        default=None,
        description=(
            "Optional chart of the query's rows. Use a line for a time series, a bar for a "
            "comparison or a stacked bar for a composition. The x and series keys must be "
            "columns of the result."
        ),
    )


class GuideArgs(Strict):
    topic: GuideTopic = Field(
        description="The handbook part: schema tables and keys, metric rules, or SQL examples."
    )


class GuideOut(BaseModel):
    topic: str = Field(description="The handbook part returned.")
    text: str = Field(description="Its Markdown or SQL, ready to read.")


class QueryOut(BaseModel):
    columns: list[str] = Field(description="Result column names, in order.")
    rows: list[dict[str, JsonValue]] = Field(description="Result rows as objects.")
    row_count: int = Field(description="How many rows are in this answer.")
    truncated: bool = Field(description="Whether more rows exist behind the limit.")
    duration_ms: int = Field(description="How long the database took.")
    error: str | None = Field(description="A refusal or query error, or null on success.")
    chart_error: str | None = Field(
        description="Why the requested chart was not drawn, or null when it was."
    )


GUIDE: Final = ToolSpec(
    name="analytics.guide",
    toolset=TOOLSET,
    description=(
        "Read the analytics handbook before writing SQL. topic=schema gives the exact tables, "
        "columns, keys and join relationships; topic=metrics gives revenue, orders, "
        "cancellations, refunds, margin and anomaly rules; topic=examples gives verified SQL. "
        "The examples are separate blocks: send one block per query. Call it for every "
        "analytics question you have not answered in this conversation."
    ),
    input=GuideArgs,
    output=GuideOut,
    effect=ToolEffect.READ,
    result_budget=GUIDE_BUDGET,
    timeout=timedelta(seconds=3),
)
QUERY: Final = ToolSpec(
    name="analytics.query",
    toolset=TOOLSET,
    description=(
        "Answer a product-analytics question with one read-only SQL query over the account's "
        "orders, sales, catalogue and daily projection. Read analytics.guide first; use the "
        "exact table and column names it gives. Aggregate in SQL, return at most 200 rows, and "
        "add a chart (line for time, bar for comparison, stacked for composition) when it "
        "makes the answer clearer. Never guess a number: if the query returns no rows, say so."
    ),
    input=QueryArgs,
    output=QueryOut,
    effect=ToolEffect.READ,
    result_budget=QUERY_BUDGET,
    timeout=timedelta(seconds=10),
)


def _handbook(topic: GuideTopic) -> str:
    name = GUIDE_FILES[topic]
    return files("gorbusha.features.analytics.knowledge").joinpath(name).read_text(encoding="utf-8")


async def guide(arguments: GuideArgs, context: ToolContext) -> ToolResult[GuideOut]:
    """The requested handbook part; a missing resource is an unavailable service."""
    del context
    try:
        text = _handbook(arguments.topic)
    except (FileNotFoundError, ModuleNotFoundError):
        return ToolResult.failed(ToolErrorCode.UNAVAILABLE)
    return ToolResult(GuideOut(topic=arguments.topic, text=text))


def _rows(columns: Sequence[str], values: Sequence[Sequence[object]]) -> list[dict[str, JsonValue]]:
    return [
        {column: cast(JsonValue, value) for column, value in zip(columns, row, strict=True)}
        for row in values
    ]


def _chart_problem(
    requested: ChartArgs, columns: Sequence[str], rows: Sequence[Mapping[str, JsonValue]]
) -> str | None:
    known = set(columns)
    if requested.x not in known:
        return "x_not_in_columns"
    if len(rows) < 2:
        return "at_least_two_rows"
    for series in requested.series:
        if series.key not in known:
            return "series_not_in_columns"
        if any(not isinstance(row.get(series.key), (int, float, type(None))) for row in rows):
            return "series_not_numeric"
    return None


def query_tool(transactions: HomeTransactions) -> ReadTool[QueryArgs, QueryOut]:
    """The bound SQL query of Leo's analytics toolset."""
    runner = SqlRunner(transactions, allowed_tables=ANALYTICS_TABLES, max_rows=QUERY_ROWS)

    async def ask(arguments: QueryArgs, context: ToolContext) -> ToolResult[QueryOut]:
        org = context.scope.org_id
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        answer = await runner.run(context.scope.home, org, arguments.sql)
        if answer.error is not None:
            return ToolResult(
                QueryOut(
                    columns=answer.columns,
                    rows=[],
                    row_count=0,
                    truncated=False,
                    duration_ms=answer.duration_ms,
                    error=answer.error,
                    chart_error=None,
                )
            )
        rows = _rows(answer.columns, answer.rows)
        chart_error = None
        artifacts: tuple[ArtifactRef, ...] = ()
        if arguments.chart is not None:
            chart_error = _chart_problem(arguments.chart, answer.columns, rows)
            if chart_error is None:
                requested = arguments.chart
                digest = hashlib.sha256(
                    f"{arguments.sql}\n{requested.model_dump_json()}".encode()
                ).hexdigest()[:16]
                artifacts = chart(
                    f"query:{context.run_id}:{digest}",
                    requested.title,
                    (
                        requested.shape,
                        requested.x,
                        [(series.key, series.label or series.key) for series in requested.series],
                    ),
                    rows,
                    stacked=requested.stacked,
                )
        return ToolResult(
            QueryOut(
                columns=answer.columns,
                rows=rows,
                row_count=len(rows),
                truncated=answer.truncated,
                duration_ms=answer.duration_ms,
                error=None,
                chart_error=chart_error,
            ),
            artifacts=artifacts,
        )

    return ReadTool(QUERY, ask)
