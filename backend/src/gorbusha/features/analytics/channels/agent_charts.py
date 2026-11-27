"""Charts built from analytics rows (AG-D10, extended to the account's analytics).

The tool counts and aggregates the rows; the model only chooses the shape, the x column and
the series. The cabinet draws the spec, never the SQL, so a chart cannot hide a table of
numbers or a different value than the answer names.
"""

import json
from collections.abc import Mapping, Sequence
from typing import Final, Literal

from pydantic import JsonValue

from gorbusha.core.agent_tools.sources import ArtifactKind, ArtifactRef

MAX_CHART_ROWS: Final = 100
MIN_CHART_ROWS: Final = 2
SPEC_FIELD: Final = "spec"

type Shape = Literal["bar", "line"]
type Series = tuple[str, str]


def chart(
    report_id: str,
    title: str,
    drawn: tuple[Shape, str, Sequence[Series]],
    rows: Sequence[Mapping[str, JsonValue]],
    *,
    stacked: bool = False,
) -> tuple[ArtifactRef, ...]:
    """The chart of a result, or none when there are too few rows or no series."""
    if len(rows) < MIN_CHART_ROWS:
        return ()
    shape, x, series = drawn
    if not series:
        return ()
    spec: dict[str, JsonValue] = {
        "shape": shape,
        "x": x,
        "stacked": stacked,
        "series": [{"key": key, "label": label} for key, label in series],
        "rows": [dict(row) for row in rows[:MAX_CHART_ROWS]],
    }
    packed = json.dumps(spec, ensure_ascii=False, separators=(",", ":"))
    return (ArtifactRef(ArtifactKind.CHART, f"chart:{report_id}", title, {SPEC_FIELD: packed}),)
