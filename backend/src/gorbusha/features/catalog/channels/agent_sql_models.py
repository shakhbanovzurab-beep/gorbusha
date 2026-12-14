"""The arguments and results of Leo's SQL reads of the catalogue, as the model sees them."""

from typing import Literal, Self

from pydantic import BaseModel, Field, JsonValue, model_validator


class Strict(BaseModel):
    """Arguments the model sends: a field the schema lacks is refused."""

    model_config = {"extra": "forbid"}


class SchemaArgs(Strict):
    """Which table to inspect, and how many rows of it to show."""

    table: str | None = Field(
        default=None,
        max_length=120,
        description=(
            "One table or view from the allowlist; omit to list every table and its columns."
        ),
    )
    sample_rows: int = Field(
        default=3, ge=0, le=5, description="Rows of that table to show as real examples."
    )


class TableSchema(BaseModel):
    """One table or view as Leo may query it."""

    name: str = Field(description="The table or view's SQL name.")
    columns: list[str] = Field(
        description='Columns as "name type", with "not null" where it applies.'
    )
    row_count: int | None = Field(
        default=None, description="Its row count when one table was asked for; else null."
    )
    sample: list[dict[str, JsonValue]] | None = Field(
        default=None, description="A few real rows when one table was asked for; else null."
    )


class SchemaOutput(BaseModel):
    """The catalogue's tables and columns, and a table's contents when asked."""

    tables: list[TableSchema] = Field(description="Tables and views in the SQL allowlist.")


class QueryProducts(Strict):
    """One read-only SQL statement over the catalogue's tables and views."""

    sql: str = Field(
        min_length=1,
        max_length=4_000,
        description=(
            "One SELECT or WITH over the tables and views catalog.schema lists for this "
            "account. Write ANSI/ISO SQL in the PostgreSQL dialect: upper-case keywords, one "
            "clause per line, explicit JOIN ... ON, aliases and qualified columns. No comments "
            "or semicolons; add LIMIT when exploring."
        ),
    )


class ProductQueryOut(BaseModel):
    """The statement's columns, rows and why it could not run."""

    columns: list[str] = Field(description="Result column names, in order.")
    rows: list[dict[str, JsonValue]] = Field(description="Result rows as objects.")
    row_count: int = Field(description="How many rows this answer holds.")
    truncated: bool = Field(description="Whether more rows exist behind the limit.")
    duration_ms: int = Field(description="How long the database took.")
    error: str | None = Field(description="A refusal or query error, or null on success.")


class SqlInput(Strict):
    """What to do with the catalogue's SQL editor."""

    action: Literal["set", "append", "clear", "run"] = Field(
        description=(
            "set or append text, clear it, or run a query. run executes it here and returns "
            "the rows; set and append only fill the editor."
        )
    )
    sql: str = Field(
        default="",
        max_length=4_000,
        description=(
            "The SQL text for set, append or run; run needs it and only reads. Write ANSI/ISO "
            "SQL in the PostgreSQL dialect: upper-case keywords, one clause per line, explicit "
            "JOIN ... ON, table aliases and a LIMIT when exploring."
        ),
    )

    @model_validator(mode="after")
    def run_has_sql(self) -> Self:
        """A run executes a statement; the editor's old text is not visible to the server."""
        if self.action == "run" and not self.sql.strip():
            message = "run needs the sql to execute"
            raise ValueError(message)
        return self


class SqlOutput(BaseModel):
    """The SQL action sent to the cabinet, and the rows a run returned."""

    action: str = Field(description="The requested action.")
    sql: str = Field(description="The SQL text, empty for clear.")
    columns: list[str] = Field(default_factory=list, description="Result columns of a run.")
    rows: list[dict[str, JsonValue]] = Field(
        default_factory=list, description="Up to 50 result rows of a run, as objects."
    )
    row_count: int = Field(default=0, description="How many rows this answer holds.")
    truncated: bool = Field(default=False, description="Whether more rows exist behind the 50.")
    duration_ms: int | None = Field(default=None, description="How long the database took.")
    error: str | None = Field(
        default=None, description="Why a run was refused or failed; null on success."
    )
