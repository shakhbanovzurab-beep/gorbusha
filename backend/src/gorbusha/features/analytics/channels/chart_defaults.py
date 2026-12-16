"""What a chart left unsaid is read from its rows, and a refusal says how to fix it.

Models often ask for a bar or a pie with only a title: the rows already show which column is
the category and which are the numbers. A missing x is the first column that is not numeric
(the first column when all are), missing series are the numeric columns besides x, up to five.
A chart that still cannot be drawn answers with its code and the fix in words, with the
columns the rows have, so the next call is right instead of the same.
"""

from collections.abc import Mapping, Sequence
from typing import Final

from pydantic import JsonValue

from gorbusha.features.analytics.channels.agent_charts import (
    AXIS_TYPES,
    SERIES_TYPES,
    ChartArgs,
    ChartSeriesArgs,
)

MAX_SERIES: Final = 5
# Модель читает эти подсказки в результате инструмента: только английский (CLAUDE.md, Prompts).
CHART_HINTS: Final[Mapping[str, str]] = {
    "x_required": "set chart.x to the category or date column",
    "series_required": 'set chart.series to the numeric columns, as [{"key": column}]',
    "two_series_required": "a correlation needs at least two numeric series",
    "x_not_in_columns": "chart.x must be one of the row keys",
    "series_not_in_columns": "each chart.series key must be one of the row keys",
    "series_not_numeric": "series values must be JSON numbers, not strings",
    "at_least_two_rows": "pass at least two rows",
    "no_columns": "rows must be objects with the chart's columns as keys",
}
HINT: Final = "{code}: {hint}. Columns of the rows: {columns}."


def _numeric(column: str, rows: Sequence[Mapping[str, JsonValue]]) -> bool:
    values = [row.get(column) for row in rows if row.get(column) is not None]
    return bool(values) and all(
        isinstance(value, (int, float)) and not isinstance(value, bool) for value in values
    )


def completed(
    requested: ChartArgs, columns: Sequence[str], rows: Sequence[Mapping[str, JsonValue]]
) -> ChartArgs:
    """The chart with its x and series read from the rows when the request left them out."""
    if requested.fields or not columns:
        return requested
    update: dict[str, object] = {}
    x = requested.x
    if x is None and requested.shape in AXIS_TYPES:
        words = [column for column in columns if not _numeric(column, rows)]
        x = words[0] if words else columns[0]
        update["x"] = x
    if not requested.series and requested.shape in SERIES_TYPES:
        numbers = [c for c in columns if c != x and _numeric(c, rows)][:MAX_SERIES]
        update["series"] = [ChartSeriesArgs(key=column) for column in numbers]
    return requested.model_copy(update=update) if update else requested


def explained(code: str | None, columns: Sequence[str]) -> str | None:
    """A refusal's code with how to fix it, or None when the chart was drawn."""
    if code is None:
        return None
    hint = CHART_HINTS.get(code.split(":", 1)[0])
    if hint is None:
        return code
    return HINT.format(code=code, hint=hint, columns=", ".join(columns) or "none")
