"""A chart of rows the model already holds: an uploaded table or another tool's data.

`analytics.query` draws a chart of the account's SQL result; this tool draws the same twenty
shapes over any rows the turn has read — a spreadsheet or CSV table from `files.read`, a
tool's rows, or figures the person pasted. The cabinet still draws the spec, never the model's
words, and the same validation as the SQL path refuses columns that are not there.
"""

import hashlib
from collections.abc import Sequence
from datetime import timedelta
from typing import Final

from pydantic import BaseModel, Field, JsonValue

from gorbusha.core.agent_tools.bindings import ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolResult
from gorbusha.core.agent_tools.spec import ToolEffect, ToolSpec
from gorbusha.features.analytics.channels.agent_charts import (
    ChartArgs,
    Strict,
    chart,
    chart_problem,
)
from gorbusha.features.analytics.channels.chart_defaults import completed, explained

TOOLSET: Final = "analytics"
BUDGET: Final = 800
MAX_DATA_ROWS: Final = 200


class DataChartArgs(Strict):
    """A chart specification and the rows it draws."""

    chart: ChartArgs = Field(description="The chart type, columns, labels and options.")
    rows: list[dict[str, JsonValue]] = Field(
        min_length=2,
        max_length=MAX_DATA_ROWS,
        description=(
            "The rows to draw, as objects with the same keys as the chart's columns. "
            "Numbers must be JSON numbers, not strings; at most 200 rows."
        ),
    )


class DataChartOut(BaseModel):
    """Whether the chart was drawn, and why not when it was not."""

    title: str = Field(description="The chart's title.")
    row_count: int = Field(description="How many rows the chart was asked to draw.")
    chart_error: str | None = Field(description="Why the chart was not drawn, or null when it was.")


CHART: Final = ToolSpec(
    name="analytics.chart",
    toolset=TOOLSET,
    description=(
        "Draw one of twenty chart types from rows you already have: a table read from an "
        "uploaded CSV or spreadsheet (files.read returns its table), or rows another tool "
        "returned. Use "
        "analytics.query instead when the numbers must come from the account's database. "
        "Pick the shape from the data: line/area for time, bar/stacked_bar for comparison "
        "and composition, scatter/bubble for relationships, pie/treemap for parts of a "
        "whole, histogram/box/violin for distributions, heatmap/correlation for matrices, "
        "waterfall for changes, funnel for stages, sankey for flows, radar for profiles, "
        "candlestick for prices, gantt for schedules and contour for a surface. Set x to the "
        "category or date column, series to numeric columns, and fields for special roles."
    ),
    input=DataChartArgs,
    output=DataChartOut,
    effect=ToolEffect.READ,
    result_budget=BUDGET,
    timeout=timedelta(seconds=5),
)


def _columns(rows: Sequence[dict[str, JsonValue]]) -> list[str]:
    """The keys of the rows, in the order they first appear."""
    return list(dict.fromkeys(key for row in rows for key in row))


def chart_tool() -> ReadTool[DataChartArgs, DataChartOut]:
    """The bound chart of rows a turn already holds."""

    async def draw(arguments: DataChartArgs, context: ToolContext) -> ToolResult[DataChartOut]:
        columns = _columns(arguments.rows)
        requested = completed(arguments.chart, columns, arguments.rows)
        error = chart_problem(requested, columns, arguments.rows)
        if error is not None:
            return ToolResult(
                DataChartOut(
                    title=requested.title,
                    row_count=len(arguments.rows),
                    chart_error=explained(error, columns),
                )
            )
        digest = hashlib.sha256(
            f"{context.run_id}\n{arguments.model_dump_json()}".encode()
        ).hexdigest()[:16]
        artifacts = chart(
            f"data:{context.run_id}:{digest}",
            requested.title,
            (
                requested.shape,
                requested.x,
                [(series.key, series.label or series.key) for series in requested.series],
            ),
            arguments.rows,
            stacked=requested.stacked,
            donut=requested.donut,
            orientation=requested.orientation,
            bins=requested.bins,
            size=requested.size,
            fields=requested.fields,
        )
        return ToolResult(
            DataChartOut(
                title=requested.title,
                row_count=len(arguments.rows),
                chart_error=None if artifacts else "no_rows",
            ),
            artifacts=artifacts,
        )

    return ReadTool(CHART, draw)
