"""A safe SQL subset over allowlisted tables (catalogue console and Leo analytics).

The caller names one `SELECT`/`WITH` statement; the catalogue may also name one `INSERT`,
`UPDATE`, `DELETE` or `TRUNCATE`. The runner refuses anything outside that set, never lets a
comment or a quoted identifier mask a keyword, and checks the statement's plan against the
tables the caller allows. Row-level security runs in the transaction, so the account
predicate is still the database's, never the statement's.
"""

import re
import time
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Final
from uuid import UUID

from sqlalchemy import text

from gorbusha.core.db.sql_guard import (
    SqlRefusalError,
    check_function_scan,
    check_plan,
    is_write,
    mask,
    truncate_target,
    validated,
)
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope

DEFAULT_MAX_ROWS: Final = 1000
DEFAULT_MAX_LENGTH: Final = 4000
# Безопасные коды ошибок базы: только вид ошибки, без текста запроса и значений.
SQLSTATE_ERRORS: Final[dict[str, str]] = {
    "42601": "syntax_error",
    "42703": "unknown_column",
    "42883": "unknown_function",
    "42P01": "unknown_table",
    "57014": "query_timeout",
}
# Безопасное имя недостающего объекта из сообщения базы: только буквы, цифры, точка и подчёркивание.
DETAIL_PATTERNS: Final[dict[str, re.Pattern[str]]] = {
    "42703": re.compile(r"^column ([A-Za-z_][A-Za-z0-9_$.]{0,79}) does not exist$"),
    "42P01": re.compile(r'^relation "?([A-Za-z_][A-Za-z0-9_$.]{0,79})"? does not exist$'),
    "42883": re.compile(r"^function ([A-Za-z_][A-Za-z0-9_$.]{0,79})\("),
}


@dataclass(frozen=True, slots=True)
class SqlAnswer:
    """Columns, rows and a readable refusal; a malformed statement is not a 500."""

    columns: list[str]
    rows: list[list[object]]
    error: str | None
    duration_ms: int
    truncated: bool = False
    error_detail: str | None = None


@dataclass(frozen=True, slots=True)
class _Prepared:
    """The checked statement and whether it may change rows."""

    execution: str
    write: bool


class SqlRunner:
    """Parses and executes one statement in the transaction's account scope."""

    def __init__(
        self,
        transactions: Transactions,
        *,
        allowed_tables: frozenset[str],
        max_rows: int = DEFAULT_MAX_ROWS,
        max_length: int = DEFAULT_MAX_LENGTH,
        allow_writes: bool = False,
    ) -> None:
        self._transactions = transactions
        self._allowed_tables = allowed_tables
        self._max_rows = max_rows
        self._max_length = max_length
        self._allow_writes = allow_writes

    async def run(self, org_id: UUID, sql: str) -> SqlAnswer:
        started = time.perf_counter()
        try:
            statement = validated(sql, self._max_length, allow_writes=self._allow_writes)
        except SqlRefusalError as refusal:
            return SqlAnswer([], [], str(refusal), _elapsed(started))
        prepared = await self._prepare(org_id, statement, started)
        if isinstance(prepared, SqlAnswer):
            return prepared
        return await self._execute(org_id, prepared, started)

    async def _prepare(self, org_id: UUID, statement: str, started: float) -> _Prepared | SqlAnswer:
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            try:
                truncate = truncate_target(statement, self._allowed_tables)
                if truncate is not None:
                    if not self._allow_writes:
                        raise SqlRefusalError("statement_not_allowed")
                    return _Prepared(f"DELETE FROM public.{truncate}", write=True)  # noqa: S608  # nosec B608 — allowlisted
                plan = await session.scalar(
                    text(f"EXPLAIN (FORMAT JSON, VERBOSE true) {statement}")
                )
                check_plan(plan, self._allowed_tables)
                check_function_scan(plan)
                write = is_write(statement, plan)
                if write and not self._allow_writes:
                    raise SqlRefusalError("statement_not_allowed")
                if not write and re.search(r"\binto\b", mask(statement).casefold()):
                    raise SqlRefusalError("keyword_not_allowed")
                return _Prepared(statement, write=write)
            except SqlRefusalError as refusal:
                return SqlAnswer([], [], str(refusal), _elapsed(started))
            except Exception as error:  # noqa: BLE001 — a refused query never leaks the statement
                code, detail = _failure(error)
                return SqlAnswer([], [], code, _elapsed(started), error_detail=detail)

    async def _execute(self, org_id: UUID, prepared: _Prepared, started: float) -> SqlAnswer:
        async with self._transactions.begin(
            TenancyScope(org_id=org_id), read_only=not (prepared.write and self._allow_writes)
        ) as session:
            try:
                values: list[Any]
                if prepared.write:
                    result = await session.execute(text(prepared.execution))  # nosec B608
                    if re.search(r"\breturning\b", mask(prepared.execution).casefold()):
                        keys = [str(key) for key in result.keys()]  # noqa: SIM118
                        values = list(result.all())
                    else:
                        keys = ["affected"]
                        values = [[max(0, getattr(result, "rowcount", 0))]]
                else:
                    result = await session.execute(
                        text(
                            f"SELECT * FROM ({prepared.execution}) AS q "  # noqa: S608  # nosec B608
                            f"LIMIT {self._max_rows + 1}"
                        )
                    )
                    keys = [str(key) for key in result.keys()]  # noqa: SIM118
                    values = list(result.all())
                truncated = len(values) > self._max_rows
                rows = [[_cell(value) for value in row] for row in values[: self._max_rows]]
            except SqlRefusalError as refusal:
                return SqlAnswer([], [], str(refusal), _elapsed(started))
            except Exception as error:  # noqa: BLE001 — a refused query never leaks the statement
                code, detail = _failure(error)
                return SqlAnswer([], [], code, _elapsed(started), error_detail=detail)
        return SqlAnswer(_labels(keys), rows, None, _elapsed(started), truncated)


def _failure(error: BaseException) -> tuple[str, str | None]:
    """A safe code and missing-object name by SQLSTATE, never the statement or its values."""
    original = getattr(error, "orig", error)
    state = getattr(original, "sqlstate", None)
    if not isinstance(state, str):
        return "query_failed", None
    code = SQLSTATE_ERRORS.get(state, "query_failed")
    pattern = DETAIL_PATTERNS.get(state)
    diag = getattr(original, "diag", None)
    message = getattr(diag, "message_primary", None) if diag is not None else None
    if pattern is None or not isinstance(message, str):
        return code, None
    match = pattern.match(message)
    return code, None if match is None else match.group(1)


def _labels(keys: list[str]) -> list[str]:
    """Keep duplicate column labels distinct so every value reaches the browser."""
    seen: dict[str, int] = {}
    labels: list[str] = []
    for key in keys:
        count = seen.get(key, 0) + 1
        seen[key] = count
        labels.append(key if count == 1 else f"{key}_{count}")
    return labels


def _cell(value: object) -> object:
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


def _elapsed(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)
