"""What a chart request left out is read from its rows (seen in production on 2026-12-15).

A model asked for a bar with only a title, and for twelve calls running got back `x_required`.
The rows name the axis (the words) and the series (the numbers), so the chart is drawn; a chart
that still cannot be drawn tells how to fix it, with the columns the rows have.
"""

import json
import uuid
from datetime import UTC, datetime, timedelta

from pydantic import JsonValue

from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.analytics.channels.agent_charts import ChartArgs
from gorbusha.features.analytics.channels.agent_data_chart import DataChartArgs, chart_tool
from gorbusha.features.analytics.channels.chart_defaults import completed, explained

ROWS: list[dict[str, JsonValue]] = [
    {"category": "Ноутбуки", "avg_price": 240007.78, "items": 90},
    {"category": "Смартфоны", "avg_price": 72729.97, "items": 367},
]


def context() -> ToolContext:
    return ToolContext(TenancyScope(uuid.uuid4()), uuid.uuid4(), datetime.now(UTC) + timedelta(1))


async def test_a_bar_with_only_a_title_is_drawn_from_the_rows() -> None:
    bare = ChartArgs.model_validate({"shape": "bar", "title": "Средняя цена"})

    result = await chart_tool().run(DataChartArgs(chart=bare, rows=ROWS), context())

    assert result.output is not None
    assert result.output.chart_error is None
    [artifact] = result.artifacts
    drawn = json.loads(artifact.fields["spec"])
    assert drawn["x"] == "category"
    assert [s["key"] for s in drawn["series"]] == ["avg_price", "items"]


def test_what_the_request_names_is_kept_and_a_refusal_says_the_fix() -> None:
    named = ChartArgs.model_validate(
        {"shape": "pie", "title": "T", "x": "category", "series": [{"key": "items"}]}
    )

    assert completed(named, list(ROWS[0]), ROWS) == named
    assert explained(None, ["a"]) is None
    assert explained("x_not_in_columns", ["category", "avg_price"]) == (
        "x_not_in_columns: chart.x must be one of the row keys. "
        "Columns of the rows: category, avg_price."
    )
