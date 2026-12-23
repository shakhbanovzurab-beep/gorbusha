"""A safe SQL subset over allowlisted tables (catalogue console and Leo analytics).

The caller names one `SELECT`/`WITH` statement; the catalogue may also name one `INSERT`,
`UPDATE`, `DELETE` or `TRUNCATE`. The runner refuses anything outside that set, never lets a
comment or a quoted identifier mask a keyword, and checks the statement's plan against the
tables the caller allows. Row-level security runs in the transaction, so the account
predicate is still the database's, never the statement's.

Row-level security chooses rows, not columns. A caller whose readers may see only some columns
of a table names them, and the statement reads a query of those columns in the table's place.

An answer has a limit in bytes as well as in rows, and the database applies it: one cell may
be hundreds of megabytes, more than the process that would have to receive it.
"""

import hashlib
import json
import re
import time
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Final
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.sql_guard import (
    SqlRefusalError,
    check_enclosed,
    check_function_scan,
    check_plan,
    is_write,
    literal,
    mask,
    truncate_target,
    validated,
)
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope

DEFAULT_MAX_ROWS: Final = 1000
DEFAULT_MAX_LENGTH: Final = 4000
# Ответ читает и собирает в JSON процесс API с пределом памяти в сотни мегабайт.
MAX_ANSWER_BYTES: Final = 4 * 1024 * 1024
TOO_LARGE: Final = "result_too_large"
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
    "42703": re.compile(r'^column "?([A-Za-z_][A-Za-z0-9_$.]{0,79})"? does not exist$'),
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

    def data_key(self) -> str:
        """The identity of the rows: the same values, in any order and however they were asked
        for, have the same key; the time the database took is no part of it."""
        rows = sorted(json.dumps(row, ensure_ascii=False, default=str) for row in self.rows)
        payload = json.dumps({"rows": rows, "truncated": self.truncated}, ensure_ascii=False)
        return hashlib.sha256(payload.encode()).hexdigest()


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
        # Запросы вместо таблиц, у которых читателю видны не все столбцы; пусто — видны все.
        self._narrowed = ""
        self._allowed_tables = allowed_tables
        self._max_rows = max_rows
        self._max_length = max_length
        self._allow_writes = allow_writes

    async def run(self, org_id: UUID, sql: str) -> SqlAnswer:
        started = time.perf_counter()
        try:
            statement = validated(sql, self._max_length, allow_writes=self._allow_writes)
        except SqlRefusalError as refusal:
            return _refused(refusal, started)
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
                explained = statement
                if self._narrowed:
                    check_enclosed(statement)
                    explained = f"WITH {self._narrowed} SELECT * FROM ({statement}) AS q"  # noqa: S608  # nosec B608 — the guard checked it
                plan = await session.scalar(
                    literal(f"EXPLAIN (FORMAT JSON, VERBOSE true) {explained}")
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
                return _refused(refusal, started)
            except Exception as error:  # noqa: BLE001 — a refused query never leaks the statement
                code, detail = _failure(error)
                return SqlAnswer([], [], code, _elapsed(started), error_detail=detail)

    async def _execute(self, org_id: UUID, prepared: _Prepared, started: float) -> SqlAnswer:
        async with self._transactions.begin(
            TenancyScope(org_id=org_id), read_only=not (prepared.write and self._allow_writes)
        ) as session:
            try:
                if prepared.write:
                    keys, values = await _written(session, prepared.execution)
                else:
                    keys, values = await _read(
                        session, prepared.execution, self._max_rows + 1, self._narrowed
                    )
                truncated = len(values) > self._max_rows
                rows = [[_cell(value) for value in row] for row in values[: self._max_rows]]
            except SqlRefusalError as refusal:
                return _refused(refusal, started)
            except Exception as error:  # noqa: BLE001 — a refused query never leaks the statement
                code, detail = _failure(error)
                return SqlAnswer([], [], code, _elapsed(started), error_detail=detail)
            if prepared.write:
                await self.after_write(session, org_id)
        return SqlAnswer(_labels(keys), rows, None, _elapsed(started), truncated)

    async def after_write(self, session: AsyncSession, org_id: UUID) -> None:
        """What a caller adds to the transaction of a write that succeeded; nothing here."""


class NarrowedSqlRunner(SqlRunner):
    """A reader that sees only the named columns of some tables: a statement reads a query of
    those columns in the table's place and cannot name the table past it."""

    def __init__(
        self,
        transactions: Transactions,
        *,
        allowed_tables: frozenset[str],
        visible_columns: Mapping[str, tuple[str, ...]],
        max_rows: int = DEFAULT_MAX_ROWS,
    ) -> None:
        super().__init__(transactions, allowed_tables=allowed_tables, max_rows=max_rows)
        self._narrowed = _narrowed(visible_columns)


async def _written(session: AsyncSession, statement: str) -> tuple[list[str], list[Any]]:
    result = await session.execute(literal(statement))
    if re.search(r"\breturning\b", mask(statement).casefold()):
        return [str(key) for key in result.keys()], list(result.all())  # noqa: SIM118
    return ["affected"], [[max(0, getattr(result, "rowcount", 0))]]


def _narrowed(visible: Mapping[str, tuple[str, ...]]) -> str:
    """The tables with only their visible columns, as queries that take the tables' names."""
    return ", ".join(
        f"{table} AS NOT MATERIALIZED (SELECT {', '.join(columns)} FROM public.{table})"  # noqa: S608  # nosec B608 — the caller's constants
        for table, columns in sorted(visible.items())
    )


async def _read(
    session: AsyncSession, statement: str, limit: int, narrowed: str
) -> tuple[list[str], list[Any]]:
    """The first rows of the statement; an answer over the byte limit stays in the database."""
    before = f"{narrowed}, " if narrowed else ""
    result = await session.execute(
        literal(
            f"WITH {before}answer_rows AS MATERIALIZED "  # noqa: S608  # nosec B608
            f"(SELECT * FROM ({statement}) AS q LIMIT {limit}), "
            "answer_size AS (SELECT count(*) AS total, "
            "coalesce(sum(octet_length((answer_rows.*)::text)), 0) AS bytes FROM answer_rows) "
            "SELECT answer_size.total, answer_size.bytes, answer_rows.* FROM answer_size "
            f"LEFT JOIN answer_rows ON answer_size.bytes <= {MAX_ANSWER_BYTES}"
        )
    )
    keys = [str(key) for key in result.keys()][2:]  # noqa: SIM118
    rows = list(result.all())
    total, size = rows[0][0], rows[0][1]
    if size > MAX_ANSWER_BYTES:
        raise SqlRefusalError(TOO_LARGE)
    return keys, [row[2:] for row in rows] if total else []


def _refused(refusal: SqlRefusalError, started: float) -> SqlAnswer:
    return SqlAnswer([], [], str(refusal), _elapsed(started), error_detail=refusal.detail)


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
