"""Leo's product-analytics tools: the handbook, one safe SQL query, and an optional chart.

The model chooses the question and the chart, never the account: the SQL runs in the
thread's account under row-level security and the runner allows only the tables of that
account's side of the market. The handbook is part of the tool result, so the model reads
the same schema, metric rules and verified examples a human analyst would.
"""

import hashlib
import json
from collections.abc import Sequence
from datetime import timedelta
from typing import Final, cast

from pydantic import BaseModel, Field, JsonValue

from gorbusha.core.agent_tools.bindings import ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.agent_tools.sources import ArtifactRef
from gorbusha.core.agent_tools.spec import ToolEffect, ToolSpec
from gorbusha.core.db.sql_query import SqlAnswer, SqlRunner
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.analytics.channels.agent_account import account_kind
from gorbusha.features.analytics.channels.agent_charts import ChartArgs, chart, chart_problem
from gorbusha.features.analytics.channels.agent_query_tables import (
    ANALYTICS_TABLES,
    STORE_TABLES,
    SUPPLIER_TABLES,
    GuideTopic,
    handbook,
)
from gorbusha.features.analytics.channels.chart_defaults import completed, explained
from gorbusha.features.workspaces.contracts import AccountKind

TOOLSET: Final = "analytics"
QUERY_BUDGET: Final = 6_000
GUIDE_BUDGET: Final = 6_000
QUERY_ROWS: Final = 200


class Strict(BaseModel):
    """Arguments the model sends: a field the schema lacks is refused."""

    model_config = {"extra": "forbid"}


class QueryArgs(Strict):
    sql: str = Field(
        min_length=1,
        max_length=4_000,
        description=(
            "One read-only SELECT or WITH over the analytics schema of this account's side. "
            "No comments, no semicolons, no writes. Aggregate and limit the result."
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
    error: str | None = Field(description="A refusal or query error code, or null on success.")
    error_detail: str | None = Field(
        default=None,
        description="For a query error, the missing column, table or function name, or null.",
    )
    chart_drawn: bool = Field(
        default=False, description="Whether a chart artifact was drawn for this result."
    )
    chart_error: str | None = Field(
        description="Why the requested chart was not drawn, or null when it was."
    )


GUIDE: Final = ToolSpec(
    name="analytics.guide",
    toolset=TOOLSET,
    description=(
        "Read the analytics handbook before writing SQL. topic=schema gives the exact tables, "
        "columns, keys and join relationships of this account's side of the market; "
        "topic=metrics gives revenue, orders, cancellations, refunds, margin, price and "
        "anomaly rules; topic=examples gives verified SQL. The examples are separate blocks: "
        "send one block per query. Call it for every analytics question you have not answered "
        "in this conversation."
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
        "orders, sales, its own-side catalogue or market views and daily projection. Read "
        "analytics.guide first; use the exact table and column names it gives. Aggregate in "
        "SQL, return at most 200 rows, and add a chart when it makes the answer clearer: "
        "line for time, bar for comparison, stacked_bar for composition, scatter/bubble for "
        "relationships, pie or treemap for parts of a whole, heatmap/correlation for matrices, "
        "box/violin for distributions, histogram for frequency, waterfall for changes, funnel "
        "for stages, sankey for flows, radar for profiles, candlestick for prices, gantt for "
        "schedules and contour for a surface. Never guess a number: if the query returns no "
        "rows, say so."
    ),
    input=QueryArgs,
    output=QueryOut,
    effect=ToolEffect.READ,
    result_budget=QUERY_BUDGET,
    timeout=timedelta(seconds=10),
    error_field="error",
)


def _rows(columns: Sequence[str], values: Sequence[Sequence[object]]) -> list[dict[str, JsonValue]]:
    return [
        {column: cast(JsonValue, value) for column, value in zip(columns, row, strict=True)}
        for row in values
    ]


def _progress_key(answer: SqlAnswer) -> str:
    """The data identity of a query result: the same values count as the same read."""
    payload = json.dumps(
        {"rows": answer.rows, "truncated": answer.truncated},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(f"analytics.query:{payload}".encode()).hexdigest()


def _query_chart(
    arguments: QueryArgs,
    context: ToolContext,
    answer: SqlAnswer,
    rows: list[dict[str, JsonValue]],
) -> tuple[str | None, tuple[ArtifactRef, ...]]:
    """The chart of a query's rows, or why it was not drawn."""
    if arguments.chart is None:
        return None, ()
    requested = completed(arguments.chart, answer.columns, rows)
    chart_error = explained(chart_problem(requested, answer.columns, rows), answer.columns)
    if chart_error is not None:
        return chart_error, ()
    digest = hashlib.sha256(f"{arguments.sql}\n{requested.model_dump_json()}".encode()).hexdigest()[
        :16
    ]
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
        donut=requested.donut,
        orientation=requested.orientation,
        bins=requested.bins,
        size=requested.size,
        fields=requested.fields,
    )
    return None, artifacts


def guide_tool(transactions: Transactions, ports: PortDirectory) -> ReadTool[GuideArgs, GuideOut]:
    """The bound account-side handbook of Leo's analytics toolset."""

    async def guidance(arguments: GuideArgs, context: ToolContext) -> ToolResult[GuideOut]:
        org = context.scope.org_id
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        kind = await account_kind(transactions, ports, org)
        if kind not in (AccountKind.STORE, AccountKind.SUPPLIER):
            return ToolResult.failed(ToolErrorCode.NOT_FOUND)
        try:
            text = handbook(arguments.topic, kind)
        except FileNotFoundError, ModuleNotFoundError:
            return ToolResult.failed(ToolErrorCode.UNAVAILABLE)
        return ToolResult(GuideOut(topic=arguments.topic, text=text))

    return ReadTool(GUIDE, guidance)


def query_tool(transactions: Transactions, ports: PortDirectory) -> ReadTool[QueryArgs, QueryOut]:
    """The bound SQL query of Leo's analytics toolset, scoped to the account's side."""
    runners = {
        AccountKind.STORE: SqlRunner(
            transactions, allowed_tables=STORE_TABLES, max_rows=QUERY_ROWS
        ),
        AccountKind.SUPPLIER: SqlRunner(
            transactions, allowed_tables=SUPPLIER_TABLES, max_rows=QUERY_ROWS
        ),
    }

    async def ask(arguments: QueryArgs, context: ToolContext) -> ToolResult[QueryOut]:
        org = context.scope.org_id
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        kind = await account_kind(transactions, ports, org)
        if kind is None:
            return ToolResult.failed(ToolErrorCode.NOT_FOUND)
        runner = runners.get(kind)
        if runner is None:
            return ToolResult.failed(ToolErrorCode.NOT_FOUND)
        answer = await runner.run(org, arguments.sql)
        if answer.error is not None:
            return ToolResult(
                QueryOut(
                    columns=answer.columns,
                    rows=[],
                    row_count=0,
                    truncated=False,
                    duration_ms=answer.duration_ms,
                    error=answer.error,
                    error_detail=answer.error_detail,
                    chart_drawn=False,
                    chart_error=None,
                )
            )
        rows = _rows(answer.columns, answer.rows)
        chart_error, artifacts = _query_chart(arguments, context, answer, rows)
        return ToolResult(
            QueryOut(
                columns=answer.columns,
                rows=rows,
                row_count=len(rows),
                truncated=answer.truncated,
                duration_ms=answer.duration_ms,
                error=None,
                error_detail=None,
                chart_drawn=bool(artifacts),
                chart_error=chart_error,
            ),
            artifacts=artifacts,
            progress_key=_progress_key(answer),
        )

    return ReadTool(QUERY, ask)


__all__ = [
    "ANALYTICS_TABLES",
    "GUIDE",
    "QUERY",
    "GuideArgs",
    "GuideOut",
    "QueryArgs",
    "QueryOut",
    "guide_tool",
    "query_tool",
]
