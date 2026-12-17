"""Arguments of Leo's file search, including its batch form."""

from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import ColumnElement

from gorbusha.features.files.infrastructure.file_records import StorageFileRecord

MAX_QUERIES: int = 20


class SearchFiles(BaseModel):
    """Arguments of the file search."""

    model_config = ConfigDict(extra="forbid")

    query: str | None = Field(
        default=None,
        min_length=1,
        max_length=120,
        description="Part of the file's name, in any language.",
    )
    queries: list[Annotated[str, Field(min_length=1, max_length=120)]] = Field(
        default_factory=list,
        max_length=MAX_QUERIES,
        description=(
            "Several name fragments or extensions to search in one call; results are merged "
            "by file id, newest first."
        ),
    )
    limit: int = Field(default=10, ge=1, le=20, description="How many files to return.")

    @model_validator(mode="after")
    def has_query(self) -> Self:
        """At least one non-empty name fragment is needed."""
        if not self.terms():
            message = "give query or queries"
            raise ValueError(message)
        return self

    def terms(self) -> tuple[str, ...]:
        """Every non-empty search fragment, trimmed and deduplicated."""
        found: list[str] = []
        for raw in (self.query, *self.queries):
            if raw is None:
                continue
            fragment = raw.strip()
            if fragment and fragment not in found:
                found.append(fragment)
        return tuple(found)

    def matches(self) -> ColumnElement[bool]:
        """The SQL name predicate matching any of this search's fragments."""
        terms = self.terms()
        column = StorageFileRecord.name
        found = column.icontains(terms[0], autoescape=True)
        for term in terms[1:]:
            found = found | column.icontains(term, autoescape=True)
        return found
