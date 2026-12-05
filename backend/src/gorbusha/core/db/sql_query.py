"""A safe SQL subset over allowlisted tables (catalogue console and Leo analytics).

The caller names one `SELECT`/`WITH` statement; the catalogue may also name one `INSERT`,
`UPDATE`, `DELETE` or `TRUNCATE`. The runner refuses anything outside that set, never lets a
comment or a quoted identifier mask a keyword, and checks the statement's plan against the
tables the caller allows. Row-level security runs in the transaction, so the account
predicate is still the database's, never the statement's.
"""

import re
import time
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Final
from uuid import UUID

from sqlalchemy import text

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope

DEFAULT_MAX_ROWS: Final = 1000
DEFAULT_MAX_LENGTH: Final = 4000
ALLOWED_SCHEMAS: Final = frozenset({"public"})
FORBIDDEN_WORDS: Final = frozenset(
    {
        "drop", "alter", "create", "rename", "comment", "grant",
        "revoke", "copy", "call", "do", "reset", "vacuum", "analyze", "explain",
        "lock", "listen", "notify", "load", "refresh", "reindex", "cluster", "discard",
        "prepare", "execute", "deallocate", "begin", "commit", "rollback", "savepoint",
        "release", "merge",
    }
)  # fmt: skip
WRITE_WORDS: Final = frozenset({"insert", "update", "delete", "truncate"})
TRUNCATE: Final = re.compile(
    r"^\s*truncate\s+(?:table\s+)?(?:(?P<schema>[a-z_][a-z0-9_$]*)\.)?"
    r"(?P<table>[a-z_][a-z0-9_$]*)\s*$",
    re.IGNORECASE,
)
FORBIDDEN_FUNCTIONS: Final = frozenset(
    {
        "set_config", "current_setting", "nextval", "setval", "lo_import", "lo_export",
        "lo_unlink", "dblink", "dblink_connect", "query_to_xml", "database_to_xml",
        "table_to_xml", "cursor_to_xml", "pg_sleep", "pg_read_file", "pg_ls_dir",
        "pg_stat_file", "pg_advisory_lock", "pg_advisory_xact_lock",
    }
)  # fmt: skip
FORBIDDEN_SCHEMAS: Final = frozenset({"pg_catalog", "information_schema", "pg_toast"})
WORD: Final = re.compile(r"[A-Za-z_][A-Za-z0-9_$]*")
FOR_UPDATE: Final = re.compile(r"\bfor\s+(?:no\s+key\s+update|key\s+share|update|share)\b")


class SqlRefusalError(ValueError):
    """The statement is outside the safe subset; the route renders the code."""


@dataclass(frozen=True, slots=True)
class SqlAnswer:
    """Columns, rows and a readable refusal; a malformed statement is not a 500."""

    columns: list[str]
    rows: list[list[object]]
    error: str | None
    duration_ms: int
    truncated: bool = False


class SqlRunner:
    """Parses and executes one statement in the transaction's account scope."""

    def __init__(
        self,
        transactions: HomeTransactions,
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

    async def run(self, home: Home, org_id: UUID, sql: str) -> SqlAnswer:
        started = time.perf_counter()
        try:
            statement = _validated(sql, self._max_length, allow_writes=self._allow_writes)
        except SqlRefusalError as refusal:
            return SqlAnswer([], [], str(refusal), _elapsed(started))
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            try:
                truncate = _truncate_target(statement, self._allowed_tables)
                if truncate is not None:
                    write = True
                    execution = f"DELETE FROM public.{truncate}"  # noqa: S608  # nosec B608 — truncate is allowlisted
                else:
                    plan = await session.scalar(
                        text(f"EXPLAIN (FORMAT JSON, VERBOSE true) {statement}")
                    )
                    _check_plan(plan, self._allowed_tables)
                    write = _is_write(statement, plan)
                    execution = statement
                    if not write and re.search(r"\binto\b", _mask(statement).casefold()):
                        raise SqlRefusalError("keyword_not_allowed")
            except SqlRefusalError as refusal:
                return SqlAnswer([], [], str(refusal), _elapsed(started))
            except Exception:  # noqa: BLE001 — a refused query never leaks the statement
                return SqlAnswer([], [], "query_failed", _elapsed(started))
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=not write
        ) as session:
            try:
                values: list[Any]
                if write:
                    result = await session.execute(text(execution))  # nosec B608
                    if re.search(r"\breturning\b", _mask(execution).casefold()):
                        keys = [str(key) for key in result.keys()]  # noqa: SIM118
                        values = list(result.all())
                    else:
                        keys = ["affected"]
                        values = [[max(0, getattr(result, "rowcount", 0))]]
                else:
                    result = await session.execute(
                        text(
                            f"SELECT * FROM ({statement}) AS q "  # noqa: S608  # nosec B608
                            f"LIMIT {self._max_rows + 1}"
                        )
                    )
                    keys = [str(key) for key in result.keys()]  # noqa: SIM118
                    values = list(result.all())
                truncated = len(values) > self._max_rows
                rows = [[_cell(value) for value in row] for row in values[: self._max_rows]]
            except SqlRefusalError as refusal:
                return SqlAnswer([], [], str(refusal), _elapsed(started))
            except Exception:  # noqa: BLE001 — a refused query never leaks the statement
                return SqlAnswer([], [], "query_failed", _elapsed(started))
        return SqlAnswer(_labels(keys), rows, None, _elapsed(started), truncated)


def _validated(sql: str, max_length: int, *, allow_writes: bool) -> str:
    """Trim one trailing semicolon and refuse everything outside one allowed statement."""
    clean = sql.strip()
    if len(clean) > max_length:
        raise SqlRefusalError("statement_too_long")
    if clean.endswith(";"):
        clean = clean[:-1].rstrip()
    masked = _mask(clean)
    lowered = masked.casefold()
    allowed = r"select|with|insert|update|delete|truncate" if allow_writes else r"select|with"
    if not re.match(rf"\s*(?:{allowed})\b", lowered):
        raise SqlRefusalError("statement_not_allowed")
    _check_words(lowered)
    _check_functions(masked)
    return clean


def _truncate_target(sql: str, allowed_tables: frozenset[str]) -> str | None:
    """One allowlisted table of a TRUNCATE; the statement itself becomes a tenant-scoped DELETE."""
    if not re.match(r"\s*truncate\b", sql, re.IGNORECASE):
        return None
    match = TRUNCATE.fullmatch(_mask(sql))
    if match is None:
        raise SqlRefusalError("statement_not_allowed")
    schema = (match.group("schema") or "public").casefold()
    table = match.group("table").casefold()
    if schema != "public":
        raise SqlRefusalError("schema_not_allowed")
    if table not in allowed_tables:
        raise SqlRefusalError("table_not_allowed")
    return table


def _is_write(statement: str, plan: Any) -> bool:  # noqa: ANN401 — EXPLAIN JSON
    """A write is a DML statement or a plan that modifies a table, even behind a CTE."""
    first = _mask(statement).casefold().lstrip().split(None, 1)[0] if statement.strip() else ""
    return first in WRITE_WORDS or _modifies(plan)


def _modifies(plan: Any) -> bool:  # noqa: ANN401 — EXPLAIN JSON
    if isinstance(plan, dict):
        if plan.get("Node Type") == "ModifyTable":
            return True
        return any(_modifies(value) for value in plan.values())
    if isinstance(plan, list):
        return any(_modifies(value) for value in plan)
    return False


def _check_words(lowered: str) -> None:
    if any(re.search(rf"\b{word}\b", lowered) for word in FORBIDDEN_WORDS):
        raise SqlRefusalError("keyword_not_allowed")
    if FOR_UPDATE.search(lowered):
        raise SqlRefusalError("keyword_not_allowed")


def _check_functions(masked: str) -> None:
    for match in WORD.finditer(masked):
        name = match.group(0).casefold()
        if name in FORBIDDEN_SCHEMAS:
            raise SqlRefusalError("schema_not_allowed")
        if (name in FORBIDDEN_FUNCTIONS or name.startswith("pg_")) and _followed_by_call(
            masked, match.end()
        ):
            raise SqlRefusalError("function_not_allowed")


def _mask(sql: str) -> str:
    """Blank string literals, refuse comments, quoted identifiers, semicolons and dollar quoting."""
    found: list[str] = []
    position = 0
    while position < len(sql):
        if sql[position] == "'":
            position = _skip_string(sql, position, found)
            continue
        _check_char(sql, position)
        found.append(sql[position])
        position += 1
    return "".join(found)


def _skip_string(sql: str, position: int, found: list[str]) -> int:
    found.append(" ")
    position += 1
    while position < len(sql):
        if sql[position] == "'":
            if sql[position : position + 2] == "''":
                found.append(" ")
                position += 2
                continue
            found.append(" ")
            return position + 1
        found.append(" ")
        position += 1
    return position


def _check_char(sql: str, position: int) -> None:
    char = sql[position]
    if char == '"':
        raise SqlRefusalError("quoted_identifier_not_allowed")
    if char == ";":
        raise SqlRefusalError("multiple_statements")
    if char == "$":
        raise SqlRefusalError("token_unexpected")
    if sql[position : position + 2] in {"--", "/*"}:
        raise SqlRefusalError("comments_not_allowed")


def _followed_by_call(sql: str, position: int) -> bool:
    while position < len(sql) and sql[position].isspace():
        position += 1
    return position < len(sql) and sql[position] == "("


def _check_plan(plan: Any, allowed_tables: frozenset[str]) -> None:  # noqa: ANN401 — EXPLAIN JSON
    """Refuse a query whose plan touches a table outside the caller's allowlist."""
    for schema, relation in _relations(plan):
        if schema not in ALLOWED_SCHEMAS or relation not in allowed_tables:
            raise SqlRefusalError("table_not_allowed")


def _relations(plan: Any) -> Iterable[tuple[str, str]]:  # noqa: ANN401 — EXPLAIN JSON
    if isinstance(plan, dict):
        relation = plan.get("Relation Name")
        if isinstance(relation, str):
            schema = plan.get("Schema")
            yield (schema if isinstance(schema, str) else "public"), relation
        for value in plan.values():
            yield from _relations(value)
    elif isinstance(plan, list):
        for value in plan:
            yield from _relations(value)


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
