"""The catalogue tables as Leo sees them before writing SQL (G1.6).

The console's allowlist names every table and view a query may read; this read tells Leo
their columns and, for one table at a time, a few real rows and the row count. Every read is
in the account's tenancy scope, so the rows are exactly the ones the person may see.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from http import HTTPStatus
from typing import Final
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.application.sql_query import ALLOWED_TABLES

SAMPLE_MAX: Final = 5
COLUMNS = text(
    "SELECT table_name, column_name, data_type, is_nullable "
    "FROM information_schema.columns "
    "WHERE table_schema = 'public' AND table_name = ANY(:tables) "
    "ORDER BY table_name, ordinal_position"
)
TYPE_LABELS: Final[Mapping[str, str]] = {
    "character varying": "varchar",
    "timestamp with time zone": "timestamptz",
    "timestamp without time zone": "timestamp",
    "double precision": "double precision",
}


@dataclass(frozen=True, slots=True)
class ColumnFacts:
    """One column as the catalogue's schema shows it."""

    name: str
    data_type: str
    nullable: bool

    def words(self) -> str:
        """The column in a compact DDL-like line."""
        return f"{self.name} {self.data_type}{'' if self.nullable else ' not null'}"


@dataclass(frozen=True, slots=True)
class TableFacts:
    """A table or view: its columns and, when asked, its row count and sample rows."""

    name: str
    columns: tuple[ColumnFacts, ...]
    row_count: int | None = None
    sample: tuple[dict[str, object], ...] | None = None


class CatalogSchema:
    """Reads the catalogue's tables, columns and sample rows for Leo's SQL."""

    def __init__(self, transactions: Transactions) -> None:
        self._transactions = transactions

    async def read(
        self,
        org_id: UUID,
        table: str | None,
        sample_rows: int,
        allowed: frozenset[str] = ALLOWED_TABLES,
    ) -> tuple[TableFacts, ...]:
        """Every allowed table's columns, or one table with its row count and sample rows; a
        store's allowlist is its market's views (ADR 0098 LO-D4)."""
        wanted = None if table is None else _checked(table, allowed)
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            names = sorted(allowed) if wanted is None else [wanted]
            columns = await _columns(session, names)
            if wanted is None:
                return tuple(TableFacts(name, tuple(columns.get(name, ()))) for name in names)
            rows = await _sample(session, wanted, sample_rows)
            count = await session.scalar(
                # nosemgrep: avoid-sqlalchemy-text — имя таблицы прошло белый список в _checked
                text(f"SELECT count(*) FROM {wanted}")  # noqa: S608  # nosec B608 — имя из allowlist
            )
            return (TableFacts(wanted, tuple(columns.get(wanted, ())), int(count or 0), rows),)


def _checked(table: str, allowed: frozenset[str]) -> str:
    """The table's name in the allowlist, or the refusal Leo can correct."""
    clean = table.strip().casefold()
    if clean not in allowed:
        raise AppError("table_not_allowed", HTTPStatus.NOT_FOUND)
    return clean


async def _columns(session: AsyncSession, names: list[str]) -> dict[str, list[ColumnFacts]]:
    rows = await session.execute(COLUMNS, {"tables": names})
    found: dict[str, list[ColumnFacts]] = {name: [] for name in names}
    for table_name, column_name, data_type, nullable in rows:
        found.setdefault(str(table_name), []).append(
            ColumnFacts(
                name=str(column_name),
                data_type=TYPE_LABELS.get(str(data_type), str(data_type)),
                nullable=str(nullable).upper() == "YES",
            )
        )
    return found


async def _sample(
    session: AsyncSession, table: str, sample_rows: int
) -> tuple[dict[str, object], ...]:
    if sample_rows <= 0:
        return ()
    rows = await session.execute(
        # nosemgrep: avoid-sqlalchemy-text — имя таблицы прошло белый список в _checked
        text(f"SELECT * FROM {table} LIMIT :limit"),  # noqa: S608  # nosec B608 — имя из allowlist
        {"limit": min(sample_rows, SAMPLE_MAX)},
    )
    keys = list(map(str, rows.keys()))
    return tuple(
        {column: _cell(value) for column, value in zip(keys, row, strict=True)} for row in rows
    )


def _cell(value: object) -> object:
    """A database value as JSON: money as a number, times and ids as strings."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, bytes):
        return value.hex()
    if isinstance(value, (dict, list, bool, int, float)) or value is None:
        return value
    return str(value)
