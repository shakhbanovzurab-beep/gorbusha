"""Read-only SQL over the catalogue (G1.6).

The console runs one `SELECT`/`WITH` statement against the catalogue tables in a
read-only transaction. The account predicate comes from row-level security, not from the
statement: the runner only checks that the query touches allowlisted tables and no
function that could change the transaction's scope.
"""

import re
import time
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import text

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope

MAX_ROWS = 1000
MAX_LENGTH = 4000
ALLOWED_TABLES = frozenset(
    {
        "products",
        "catalog_products",
        "catalog_product_aliases",
        "product_offers",
        "vendors",
        "price_lists",
        "price_list_imports",
        "markup_rules",
        "markup_overrides",
        "market_listings",
        "catalog_views",
        "catalog_exports",
        "catalog_automation",
        "catalog_runs",
        "analytics_catalog_health",
    }
)
ALLOWED_SCHEMAS = frozenset({"public"})
FORBIDDEN_WORDS = frozenset(
    {
        "insert",
        "update",
        "delete",
        "drop",
        "alter",
        "create",
        "truncate",
        "grant",
        "revoke",
        "copy",
        "call",
        "do",
        "set",
        "reset",
        "vacuum",
        "analyze",
        "explain",
        "lock",
        "listen",
        "notify",
        "load",
        "refresh",
        "reindex",
        "cluster",
        "discard",
        "prepare",
        "execute",
        "deallocate",
        "begin",
        "commit",
        "rollback",
        "savepoint",
        "release",
        "merge",
        "into",
    }
)
FORBIDDEN_FUNCTIONS = frozenset(
    {
        "set_config",
        "current_setting",
        "nextval",
        "setval",
        "lo_import",
        "lo_export",
        "lo_unlink",
        "dblink",
        "dblink_connect",
        "query_to_xml",
        "database_to_xml",
        "table_to_xml",
        "cursor_to_xml",
        "pg_sleep",
        "pg_read_file",
        "pg_ls_dir",
        "pg_stat_file",
        "pg_advisory_lock",
        "pg_advisory_xact_lock",
    }
)
FORBIDDEN_SCHEMAS = frozenset({"pg_catalog", "information_schema", "pg_toast"})
WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_$]*")
FOR_UPDATE = re.compile(r"\bfor\s+(?:no\s+key\s+update|key\s+share|update|share)\b")


class SqlRefusalError(ValueError):
    """The statement is outside the safe subset; the route renders the code."""


@dataclass(frozen=True, slots=True)
class SqlAnswer:
    """Columns, rows and a readable refusal; a malformed statement is not a 500."""

    columns: list[str]
    rows: list[list[object]]
    error: str | None
    duration_ms: int


class SqlRunner:
    """Parses and executes one statement in the supplier's account scope."""

    def __init__(self, transactions: HomeTransactions) -> None:
        self._transactions = transactions

    async def run(self, home: Home, org_id: UUID, sql: str) -> SqlAnswer:
        started = time.perf_counter()
        try:
            statement = _validated(sql)
        except SqlRefusalError as refusal:
            return SqlAnswer([], [], str(refusal), _elapsed(started))
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            try:
                plan = await session.scalar(
                    text(f"EXPLAIN (FORMAT JSON, VERBOSE true) {statement}")
                )
                _check_plan(plan)
                result = await session.execute(
                    text(
                        f"SELECT * FROM ({statement}) AS q "  # noqa: S608  # nosec B608
                        f"LIMIT {MAX_ROWS + 1}"
                    )
                )
                keys = [str(key) for key in result.keys()]  # noqa: SIM118 — a SQLAlchemy keys view
                rows = [[_cell(value) for value in row] for row in result.all()[:MAX_ROWS]]
            except SqlRefusalError as refusal:
                return SqlAnswer([], [], str(refusal), _elapsed(started))
            except Exception:  # noqa: BLE001 — a refused query never leaks the statement
                return SqlAnswer([], [], "query_failed", _elapsed(started))
        return SqlAnswer(_labels(keys), rows, None, _elapsed(started))


def _validated(sql: str) -> str:
    """Trim one trailing semicolon and refuse everything outside one read-only SELECT."""
    clean = sql.strip()
    if len(clean) > MAX_LENGTH:
        raise SqlRefusalError("statement_too_long")
    if clean.endswith(";"):
        clean = clean[:-1].rstrip()
    masked = _mask(clean)
    lowered = masked.casefold()
    if not re.match(r"\s*(select|with)\b", lowered):
        raise SqlRefusalError("select_expected")
    _check_words(lowered)
    _check_functions(masked)
    return clean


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


def _check_plan(plan: Any) -> None:  # noqa: ANN401 — EXPLAIN returns JSON
    """Refuse a query whose plan touches anything outside the catalogue."""
    for schema, relation in _relations(plan):
        if schema not in ALLOWED_SCHEMAS or relation not in ALLOWED_TABLES:
            raise SqlRefusalError("table_not_allowed")


def _relations(plan: Any) -> Iterable[tuple[str, str]]:  # noqa: ANN401 — EXPLAIN returns JSON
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
