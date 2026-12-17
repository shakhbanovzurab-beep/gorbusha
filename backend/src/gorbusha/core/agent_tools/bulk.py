"""One typed report shared by the slices' bulk write tools.

A bulk tool takes a list of objects in one call, plans the whole batch as one effect and
returns a `BulkResult`: the number requested, succeeded and failed, and one `BulkItemResult`
for every object in the order it was named. The Action Gateway applies the planned effect
once after one approval; the per-object report lets the model and the person see partial
success without a second call. `bulk_counts` reads the same counts from a stored item output.
"""

from collections.abc import Mapping
from typing import Literal

from pydantic import BaseModel, Field, JsonValue


class BulkItemResult(BaseModel):
    """What one object of a bulk operation became."""

    key: str = Field(description="The object this result is for.")
    status: Literal["succeeded", "failed"] = Field(
        description="Whether the change to this object took effect."
    )
    code: str | None = Field(
        default=None, description="The error code when the change did not take effect."
    )
    detail: dict[str, JsonValue] = Field(
        default_factory=dict,
        description=(
            "Small facts about this object, such as goods moved or the category that covered it."
        ),
    )


class BulkResult(BaseModel):
    """The counted outcome of a bulk operation and every object's detail."""

    requested: int = Field(description="How many objects the call named.")
    succeeded: int = Field(description="How many objects changed.")
    failed: int = Field(description="How many objects did not change.")
    items: list[BulkItemResult] = Field(
        description="The result for every object, in the order named."
    )


def bulk_counts(output: Mapping[str, JsonValue] | None) -> tuple[int, int, int] | None:
    """The requested, succeeded and failed counts of a stored bulk output; None otherwise."""
    if not isinstance(output, Mapping):
        return None
    values = (output.get("requested"), output.get("succeeded"), output.get("failed"))
    if not all(isinstance(value, int) and not isinstance(value, bool) for value in values):
        return None
    requested, succeeded, failed = (int(value) for value in values if isinstance(value, int))
    if requested < 0 or succeeded < 0 or failed < 0:
        return None
    return requested, succeeded, failed
