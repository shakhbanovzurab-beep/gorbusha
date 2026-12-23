"""Leo's product-analytics tools: the handbook, one safe SQL query, and an optional chart.

The model chooses the question and the chart, never the account: the SQL runs in the
thread's account under row-level security and the runner allows only the tables of that
account's side of the market. The handbook is part of the tool result, so the model reads
the same schema, metric rules and verified examples a human analyst would.
"""

import hashlib
import math
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Final, cast

from pydantic import BaseModel, Field, JsonValue

from gorbusha.core.agent_tools.bindings import ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.agent_tools.sources import ArtifactRef
from gorbusha.core.agent_tools.spec import ToolEffect, ToolSpec
from gorbusha.core.db.sql_query import NarrowedSqlRunner, SqlAnswer
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.business_calendar import BusinessCalendar
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.analytics.channels.agent_account import account_kind
from gorbusha.features.analytics.channels.agent_charts import ChartArgs, chart, chart_problem
from gorbusha.features.analytics.channels.agent_query_card import CARD
from gorbusha.features.analytics.channels.agent_query_tables import (
    ANALYTICS_TABLES,
    TABLES,
    VISIBLE_COLUMNS,
    GuideTopic,
    handbook,
)
from gorbusha.features.analytics.channels.chart_defaults import completed, explained
from gorbusha.features.analytics.domain.windows import StorePeriod, store_window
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
        description=CARD,
    )
    totals: list[str] = Field(
        default_factory=list,
        max_length=12,
        description=(
            "Result columns to add up: money, units, counts; never a price per unit, a "
            "percentage or an average."
        ),
    )
    chart: ChartArgs | None = Field(
        default=None,
        description="A chart of these rows, when it makes the answer clearer.",
    )


class GuideArgs(Strict):
    topic: GuideTopic = Field(
        description="Every table and column, metric and anomaly rules, or sample SQL."
    )


class GuideOut(BaseModel):
    topic: str = Field(description="The handbook part returned.")
    text: str = Field(description="Its Markdown or SQL, ready to read.")


class QueryOut(BaseModel):
    columns: list[str] = Field(description="Result column names, in order.")
    rows: list[dict[str, JsonValue]] = Field(description="Result rows as objects.")
    row_count: int = Field(description="How many rows are in this answer.")
    sums_of_these_rows: dict[str, float] = Field(
        default_factory=dict,
        description="The sum over these rows only, of each column named in totals.",
    )
    truncated: bool = Field(description="Whether more rows exist behind the limit.")
    windows: str = Field(
        default="", description="The usual windows in business days; name a period by these dates."
    )
    duration_ms: int = Field(description="How long the database took.")
    error: str | None = Field(description="A refusal or query error code, or null on success.")
    error_detail: str | None = Field(
        default=None,
        description="The missing or refused column, table, function or word, or null.",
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
        "The long handbook behind analytics.query: read a topic only when the query's own "
        "description lacks a column or a rule."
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
        "Answer a question about the account's numbers with one read-only SQL query over its "
        "orders, sales, goods, the market's offers and the daily totals. The sql argument "
        "describes the tables and rules: write the query at once and make it return everything "
        "the answer needs. No rows means there is nothing to count; an error means the query "
        "failed, not that there is nothing."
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


def _totals(asked: Sequence[str], rows: Sequence[dict[str, JsonValue]]) -> dict[str, float]:
    """The sums the model asked for, so that it adds nothing up itself. Which columns may be
    added is its choice: the server cannot tell a price per unit from money by its value."""
    totals: dict[str, float] = {}
    for column in asked:
        values = [row[column] for row in rows if row.get(column) is not None]
        numbers = [v for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]
        if numbers and len(numbers) == len(values):
            totals[column] = round(math.fsum(numbers), 2)
    return totals


def _windows(today: date) -> str:
    """The windows people ask about, each with the one before it, as dates."""
    told = [f"today {today}"]
    for period in (StorePeriod.WEEK, StorePeriod.MONTH):
        window = store_window(period, today)
        told.append(
            f"last {window.days} days {window.start} to {window.end}, the {window.days} days "
            f"before {window.previous_start} to {window.previous_end}"
        )
    return "; ".join(told)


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


def query_tool(
    transactions: Transactions, ports: PortDirectory, business: BusinessCalendar
) -> ReadTool[QueryArgs, QueryOut]:
    """The bound SQL query of Leo's analytics toolset, scoped to the account's side."""
    runners = {
        kind: NarrowedSqlRunner(
            transactions,
            allowed_tables=tables,
            max_rows=QUERY_ROWS,
            visible_columns=VISIBLE_COLUMNS[kind],
        )
        for kind, tables in TABLES.items()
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
                sums_of_these_rows=_totals(arguments.totals, rows),
                truncated=answer.truncated,
                windows=_windows(business.date_of(datetime.now(UTC))),
                duration_ms=answer.duration_ms,
                error=None,
                error_detail=None,
                chart_drawn=bool(artifacts),
                chart_error=chart_error,
            ),
            artifacts=artifacts,
            progress_key=answer.data_key(),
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
