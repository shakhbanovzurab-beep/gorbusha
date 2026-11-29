"""Leo's twenty chart shapes: the spec the tool builds and the columns it refuses."""

import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Final

import pytest
from pydantic import JsonValue

from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.sources import ArtifactKind
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.analytics.channels.agent_charts import (
    ChartArgs,
    chart,
    chart_problem,
)
from gorbusha.features.analytics.channels.agent_data_chart import DataChartArgs, chart_tool
from gorbusha.features.files.channels.agent_tool_reads import table_rows

COLUMNS: Final = [
    "month",
    "revenue",
    "orders",
    "users",
    "price",
    "size",
    "x",
    "y",
    "value",
    "open",
    "high",
    "low",
    "close",
    "source",
    "target",
    "label",
    "start",
    "end",
]
ROWS: Final[list[dict[str, JsonValue]]] = [
    {
        "month": "2026-01",
        "revenue": 120,
        "orders": 4,
        "users": 30,
        "price": 12.5,
        "size": 8,
        "x": 1,
        "y": 1,
        "value": 3,
        "open": 10,
        "high": 14,
        "low": 9,
        "close": 13,
        "source": "Visit",
        "target": "Buy",
        "label": "Delivery",
        "start": "2026-01-01",
        "end": "2026-01-05",
    },
    {
        "month": "2026-02",
        "revenue": 180,
        "orders": 7,
        "users": 42,
        "price": 18.0,
        "size": 12,
        "x": 2,
        "y": 2,
        "value": 7,
        "open": 13,
        "high": 19,
        "low": 11,
        "close": 18,
        "source": "Visit",
        "target": "Buy",
        "label": "Payment",
        "start": "2026-01-04",
        "end": "2026-01-09",
    },
    {
        "month": "2026-03",
        "revenue": 90,
        "orders": 3,
        "users": 25,
        "price": 9.5,
        "size": 5,
        "x": 3,
        "y": 1,
        "value": 5,
        "open": 18,
        "high": 20,
        "low": 8,
        "close": 9,
        "source": "Buy",
        "target": "Repeat",
        "label": "Packaging",
        "start": "2026-01-08",
        "end": "2026-01-12",
    },
]


def spec(**kwargs: object) -> ChartArgs:
    """A chart request with the test's overrides."""
    return ChartArgs.model_validate(
        {
            "title": "Chart",
            "x": "month",
            "series": [{"key": "revenue", "label": "Revenue"}],
            **kwargs,
        }
    )


def drawn_shape(arguments: ChartArgs) -> str:
    """The shape of the artifact the tool builds, or the refusal."""
    problem = chart_problem(arguments, COLUMNS, ROWS)
    assert problem is None
    artifacts = chart(
        "test",
        arguments.title,
        (
            arguments.shape,
            arguments.x,
            [(series.key, series.label or series.key) for series in arguments.series],
        ),
        ROWS,
        stacked=arguments.stacked,
        donut=arguments.donut,
        orientation=arguments.orientation,
        bins=arguments.bins,
        size=arguments.size,
        fields=arguments.fields,
    )
    assert len(artifacts) == 1
    packed = artifacts[0].fields["spec"]
    return json.loads(packed)["shape"]


@pytest.mark.parametrize(
    ("arguments", "shape"),
    [
        (spec(shape="line"), "line"),
        (spec(shape="bar"), "bar"),
        (
            ChartArgs.model_validate(
                {
                    "title": "Scatter",
                    "shape": "scatter",
                    "x": "price",
                    "series": [{"key": "value"}],
                }
            ),
            "scatter",
        ),
        (spec(shape="area"), "area"),
        (spec(shape="stacked_bar", series=[{"key": "revenue"}, {"key": "orders"}]), "stacked_bar"),
        (
            ChartArgs.model_validate(
                {"title": "Histogram", "shape": "histogram", "series": [{"key": "revenue"}]}
            ),
            "histogram",
        ),
        (spec(shape="box"), "box"),
        (
            ChartArgs.model_validate(
                {
                    "title": "Heatmap",
                    "shape": "heatmap",
                    "fields": {"x": "x", "y": "y", "value": "value"},
                }
            ),
            "heatmap",
        ),
        (
            ChartArgs.model_validate(
                {
                    "title": "Correlation",
                    "shape": "correlation",
                    "series": [{"key": "revenue"}, {"key": "orders"}],
                }
            ),
            "correlation",
        ),
        (
            ChartArgs.model_validate(
                {
                    "title": "Bubble",
                    "shape": "bubble",
                    "x": "price",
                    "series": [{"key": "value"}],
                    "size": "size",
                }
            ),
            "bubble",
        ),
        (spec(shape="pie", donut=True), "pie"),
        (spec(shape="treemap"), "treemap"),
        (spec(shape="waterfall"), "waterfall"),
        (spec(shape="funnel"), "funnel"),
        (
            ChartArgs.model_validate(
                {
                    "title": "Sankey",
                    "shape": "sankey",
                    "fields": {"source": "source", "target": "target", "value": "value"},
                }
            ),
            "sankey",
        ),
        (spec(shape="radar", series=[{"key": "revenue"}, {"key": "orders"}]), "radar"),
        (
            ChartArgs.model_validate(
                {
                    "title": "Candlestick",
                    "shape": "candlestick",
                    "x": "month",
                    "fields": {"open": "open", "high": "high", "low": "low", "close": "close"},
                }
            ),
            "candlestick",
        ),
        (
            ChartArgs.model_validate(
                {
                    "title": "Gantt",
                    "shape": "gantt",
                    "fields": {"label": "label", "start": "start", "end": "end"},
                }
            ),
            "gantt",
        ),
        (spec(shape="violin"), "violin"),
        (
            ChartArgs.model_validate(
                {
                    "title": "Contour",
                    "shape": "contour",
                    "fields": {"x": "x", "y": "y", "value": "value"},
                }
            ),
            "contour",
        ),
    ],
)
def test_every_chart_shape_builds_its_spec(arguments: ChartArgs, shape: str) -> None:
    assert drawn_shape(arguments) == shape


def problem(arguments: ChartArgs, rows: list[dict[str, JsonValue]] = ROWS) -> str | None:
    """The refusal for these rows."""
    return chart_problem(arguments, COLUMNS, rows)


def test_refusals_name_the_missing_column_or_series() -> None:
    assert problem(spec(shape="bar"), ROWS[:1]) == "at_least_two_rows"
    assert problem(spec(shape="bar", x=None)) == "x_required"
    assert (
        problem(ChartArgs.model_validate({"title": "x", "shape": "bar", "x": "month"}))
        == "series_required"
    )
    assert problem(spec(shape="bar", x="nope")) == "x_not_in_columns"
    assert problem(spec(shape="bar", series=[{"key": "month"}])) == "series_not_numeric"
    assert problem(spec(shape="bar", series=[{"key": "nope"}])) == "series_not_in_columns"
    assert (
        problem(
            ChartArgs.model_validate(
                {"title": "x", "shape": "correlation", "series": [{"key": "revenue"}]}
            )
        )
        == "two_series_required"
    )
    candle = ChartArgs.model_validate(
        {"title": "x", "shape": "candlestick", "x": "month", "fields": {"open": "open"}}
    )
    assert chart_problem(candle, [column for column in COLUMNS if column != "high"], ROWS) == (
        "field_not_in_columns:high"
    )
    assert (
        problem(
            ChartArgs.model_validate(
                {
                    "title": "x",
                    "shape": "bubble",
                    "x": "price",
                    "series": [{"key": "value"}],
                    "size": "nope",
                }
            )
        )
        == "size_not_in_columns"
    )


def test_heatmap_long_form_needs_no_series_and_a_flat_file_parses_into_rows() -> None:
    long_form = ChartArgs.model_validate(
        {"title": "Heatmap", "shape": "heatmap", "fields": {"x": "x", "y": "y", "value": "value"}}
    )
    assert problem(long_form) is None
    columns, rows, sheet, truncated = table_rows(
        "month,revenue\nJan,120\nFeb,\"1,5\"\nMar,\n", None, 10, text_truncated=False
    )
    assert (columns, sheet, truncated) == (["month", "revenue"], None, False)
    assert rows == [
        {"month": "Jan", "revenue": 120},
        {"month": "Feb", "revenue": 1.5},
        {"month": "Mar", "revenue": None},
    ]
    two = table_rows(
        "# One\na\tb\n1\t2\n# Two\na\tb\n3\t4\n", "Two", 10, text_truncated=False
    )
    assert two[1] == [{"a": 3, "b": 4}]


async def test_the_data_chart_tool_draws_rows_a_turn_already_has() -> None:
    tool = chart_tool()
    context = ToolContext(
        TenancyScope(Home.RU, uuid.uuid4()),
        uuid.uuid4(),
        datetime.now(UTC) + timedelta(minutes=1),
    )
    result = await tool.run(
        DataChartArgs(chart=spec(shape="bar"), rows=ROWS), context
    )
    assert result.output is not None
    assert result.output.chart_error is None
    [artifact] = result.artifacts
    assert artifact.kind is ArtifactKind.CHART
    assert json.loads(artifact.fields["spec"])["rows"][0]["revenue"] == 120


async def test_the_data_chart_tool_names_the_column_it_lacks() -> None:
    tool = chart_tool()
    context = ToolContext(
        TenancyScope(Home.RU, uuid.uuid4()),
        uuid.uuid4(),
        datetime.now(UTC) + timedelta(minutes=1),
    )
    result = await tool.run(
        DataChartArgs(chart=spec(shape="bar", x="nope"), rows=ROWS), context
    )
    assert result.output is not None
    assert result.output.chart_error == "x_not_in_columns"
    assert result.artifacts == ()
