"""Charts built from analytics rows (AG-D10, extended to Leo's twenty visualisations).

The tool counts and aggregates the rows; the model chooses the chart type, the columns and
the labels. The cabinet draws the spec, never the SQL, so a chart cannot hide a table of
numbers or a different value than the answer names.
"""

import json
from collections.abc import Mapping, Sequence
from typing import Final, Literal

from pydantic import BaseModel, Field, JsonValue

from gorbusha.core.agent_tools.sources import ArtifactKind, ArtifactRef

MAX_CHART_ROWS: Final = 100
MIN_CHART_ROWS: Final = 2
SPEC_FIELD: Final = "spec"

type ChartType = Literal[
    "line",
    "bar",
    "scatter",
    "area",
    "stacked_bar",
    "histogram",
    "box",
    "heatmap",
    "correlation",
    "bubble",
    "pie",
    "treemap",
    "waterfall",
    "funnel",
    "sankey",
    "radar",
    "candlestick",
    "gantt",
    "violin",
    "contour",
]
type Series = tuple[str, str]


class Strict(BaseModel):
    """Arguments the model sends: a field the schema lacks is refused."""

    model_config = {"extra": "forbid"}


class ChartSeriesArgs(Strict):
    key: str = Field(min_length=1, max_length=40, description="A numeric result column.")
    label: str | None = Field(
        default=None, max_length=60, description="The series label in the answer's language."
    )


class ChartArgs(Strict):
    shape: ChartType = Field(
        default="bar",
        description=(
            "The chart type: line, bar, scatter, area, stacked_bar, histogram, box, heatmap, "
            "correlation, bubble, pie, treemap, waterfall, funnel, sankey, radar, candlestick, "
            "gantt, violin or contour. Pick it from the question and the result's shape."
        ),
    )
    x: str | None = Field(
        default=None, max_length=40, description="The x/category/date result column."
    )
    series: list[ChartSeriesArgs] = Field(
        default_factory=list,
        max_length=5,
        description=(
            "One to five numeric result columns; the first is the value for pie, funnel, "
            "treemap and waterfall."
        ),
    )
    title: str = Field(min_length=1, max_length=120, description="The chart title.")
    stacked: bool = Field(default=False, description="Stack the series instead of grouping.")
    donut: bool = Field(default=False, description="Make a pie chart a donut.")
    orientation: Literal["vertical", "horizontal"] = Field(
        default="vertical", description="Bars: vertical or horizontal."
    )
    bins: int = Field(default=12, ge=2, le=100, description="Histogram bins.")
    size: str | None = Field(
        default=None, max_length=40, description="Bubble size result column."
    )
    fields: dict[str, str] | None = Field(
        default=None,
        description=(
            "Special columns by role: open/high/low/close (candlestick), source/target/value "
            "(sankey), label/start/end (gantt), x/y/value (contour or heatmap long form)."
        ),
    )


_AXIS_TYPES: Final = frozenset(
    {
        "line",
        "bar",
        "scatter",
        "area",
        "stacked_bar",
        "box",
        "heatmap",
        "bubble",
        "pie",
        "treemap",
        "waterfall",
        "funnel",
        "radar",
        "candlestick",
        "violin",
    }
)
_SERIES_TYPES: Final = frozenset(
    {
        "line",
        "bar",
        "scatter",
        "area",
        "stacked_bar",
        "histogram",
        "box",
        "heatmap",
        "bubble",
        "pie",
        "treemap",
        "waterfall",
        "funnel",
        "radar",
        "violin",
        "correlation",
    }
)
_FIELD_ROLES: Final[Mapping[str, tuple[str, ...]]] = {
    "candlestick": ("open", "high", "low", "close"),
    "gantt": ("label", "start", "end"),
    "sankey": ("source", "target", "value"),
    "contour": ("x", "y", "value"),
}


def chart_problem(
    requested: ChartArgs, columns: Sequence[str], rows: Sequence[Mapping[str, JsonValue]]
) -> str | None:
    """Why the requested chart cannot be drawn over these rows, or None."""
    if len(rows) < MIN_CHART_ROWS:
        return "at_least_two_rows"
    known = set(columns)
    if not known:
        return "no_columns"
    return _column_problem(requested, known, rows) or _type_problem(requested, known)


def _column_problem(
    requested: ChartArgs, known: set[str], rows: Sequence[Mapping[str, JsonValue]]
) -> str | None:
    """The requested columns and their values."""
    if requested.x is not None and requested.x not in known:
        return "x_not_in_columns"
    for series in requested.series:
        if series.key not in known:
            return "series_not_in_columns"
        if any(not isinstance(row.get(series.key), (int, float, type(None))) for row in rows):
            return "series_not_numeric"
    for role, column in (requested.fields or {}).items():
        if column not in known:
            return f"field_not_in_columns:{role}"
    if requested.size is not None and requested.size not in known:
        return "size_not_in_columns"
    return None


def _type_problem(requested: ChartArgs, known: set[str]) -> str | None:
    """What this chart type needs beyond its columns."""
    fields = requested.fields or {}
    heatmap_long = requested.shape == "heatmap" and "value" in fields and "y" in fields
    return (
        _shape_problem(requested, heatmap_long=heatmap_long)
        or _role_problem(requested, known)
        or _heatmap_problem(requested, known, heatmap_long=heatmap_long)
    )


def _shape_problem(requested: ChartArgs, *, heatmap_long: bool) -> str | None:
    """The axis, series and correlation a shape requires."""
    if requested.shape in _AXIS_TYPES and requested.x is None and not heatmap_long:
        return "x_required"
    if requested.shape in _SERIES_TYPES and not requested.series and not heatmap_long:
        return "series_required"
    if requested.shape == "correlation" and len(requested.series) < 2:
        return "two_series_required"
    return None


def _role_problem(requested: ChartArgs, known: set[str]) -> str | None:
    """The special columns a shape names by role."""
    fields = requested.fields or {}
    for role in _FIELD_ROLES.get(requested.shape, ()):
        if fields.get(role, role) not in known:
            return f"field_not_in_columns:{role}"
    return None


def _heatmap_problem(
    requested: ChartArgs, known: set[str], *, heatmap_long: bool
) -> str | None:
    """The x/y/value columns of a long-form heatmap."""
    if not heatmap_long:
        return None
    fields = requested.fields or {}
    x_column = fields.get("x") or requested.x
    if x_column is None:
        return "x_required"
    for role in ("y", "value"):
        if fields[role] not in known:
            return f"field_not_in_columns:{role}"
    return None if x_column in known else "field_not_in_columns:x"


def chart(  # noqa: PLR0913 — the chart's public options
    report_id: str,
    title: str,
    drawn: tuple[ChartType, str | None, Sequence[Series]],
    rows: Sequence[Mapping[str, JsonValue]],
    *,
    stacked: bool = False,
    donut: bool = False,
    orientation: Literal["vertical", "horizontal"] = "vertical",
    bins: int = 12,
    size: str | None = None,
    fields: Mapping[str, str] | None = None,
) -> tuple[ArtifactRef, ...]:
    """The chart of a result, or none when there are too few rows or no series."""
    if len(rows) < MIN_CHART_ROWS:
        return ()
    shape, x, series = drawn
    if not series and fields is None:
        return ()
    spec: dict[str, JsonValue] = {
        "shape": shape,
        "x": x,
        "stacked": stacked,
        "donut": donut,
        "orientation": orientation,
        "bins": bins,
        "series": [{"key": key, "label": label} for key, label in series],
        "rows": [dict(row) for row in rows[:MAX_CHART_ROWS]],
        "fields": dict(fields or {}),
        "size": size,
    }
    packed = json.dumps(spec, ensure_ascii=False, separators=(",", ":"))
    return (ArtifactRef(ArtifactKind.CHART, f"chart:{report_id}", title, {SPEC_FIELD: packed}),)
