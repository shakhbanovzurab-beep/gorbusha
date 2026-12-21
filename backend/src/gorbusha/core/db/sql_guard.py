"""The safe SQL subset's checks: one allowed statement over allowlisted tables (G1.6).

A statement is one `SELECT`/`WITH`, or — where the caller allows writes — one `INSERT`,
`UPDATE`, `DELETE` or `TRUNCATE`. No comment, quoted identifier, dollar quote or second
statement may mask a keyword. Forbidden words, functions and schemas are refused, and a
statement's plan may touch only the tables its caller allows. Row-level security runs in the
transaction, so the account predicate is still the database's, never the statement's.
"""

import re
from collections.abc import Iterable
from typing import Any, Final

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
ALLOWED_TABLE_FUNCTIONS: Final = frozenset({"generate_series"})
FORBIDDEN_FUNCTIONS: Final = frozenset(
    {
        "set_config", "current_setting", "nextval", "setval", "lo_import", "lo_export",
        "lo_unlink", "dblink", "dblink_connect", "query_to_xml", "database_to_xml",
        "table_to_xml", "cursor_to_xml", "pg_sleep", "pg_read_file", "pg_ls_dir",
        "pg_stat_file", "pg_advisory_lock", "pg_advisory_xact_lock",
        # SECURITY DEFINER helpers meant for their owning slice, never for arbitrary SQL.
        "complaints_account_members", "api_access_telegram_by_account", "meetings_live_facts",
        "workspaces_public_owners", "files_keys_in_use", "tasks_keep_sticker_values",
        "workspaces_public_account", "workspaces_public_stores",
    }
)  # fmt: skip
FORBIDDEN_SCHEMAS: Final = frozenset({"pg_catalog", "information_schema", "pg_toast"})
WORD: Final = re.compile(r"[A-Za-z_][A-Za-z0-9_$]*")
FOR_UPDATE: Final = re.compile(r"\bfor\s+(?:no\s+key\s+update|key\s+share|update|share)\b")


class SqlRefusalError(ValueError):
    """The statement is outside the safe subset; the route renders the code."""


def validated(sql: str, max_length: int, *, allow_writes: bool) -> str:
    """Trim one trailing semicolon and refuse everything outside one allowed statement."""
    clean = sql.strip()
    if len(clean) > max_length:
        raise SqlRefusalError("statement_too_long")
    if clean.endswith(";"):
        clean = clean[:-1].rstrip()
    masked = mask(clean)
    lowered = masked.casefold()
    allowed = r"select|with|insert|update|delete|truncate" if allow_writes else r"select|with"
    if not re.match(rf"\s*(?:{allowed})\b", lowered):
        raise SqlRefusalError("statement_not_allowed")
    _check_words(lowered)
    _check_functions(masked)
    return clean


def check_function_scan(plan: Any) -> None:  # noqa: ANN401 — EXPLAIN JSON
    """Refuse table functions in a plan except safe series generators; they can expose
    another slice's SECURITY DEFINER helper."""
    if isinstance(plan, dict):
        if plan.get("Node Type") == "Function Scan":
            name = plan.get("Function Name")
            if name not in ALLOWED_TABLE_FUNCTIONS:
                raise SqlRefusalError("function_not_allowed")
        for value in plan.values():
            check_function_scan(value)
    elif isinstance(plan, list):
        for value in plan:
            check_function_scan(value)


def truncate_target(sql: str, allowed_tables: frozenset[str]) -> str | None:
    """One allowlisted table of a TRUNCATE; the statement itself becomes a tenant-scoped DELETE."""
    if not re.match(r"\s*truncate\b", sql, re.IGNORECASE):
        return None
    match = TRUNCATE.fullmatch(mask(sql))
    if match is None:
        raise SqlRefusalError("statement_not_allowed")
    schema = (match.group("schema") or "public").casefold()
    table = match.group("table").casefold()
    if schema != "public":
        raise SqlRefusalError("schema_not_allowed")
    if table not in allowed_tables:
        raise SqlRefusalError("table_not_allowed")
    return table


def is_write(statement: str, plan: Any) -> bool:  # noqa: ANN401 — EXPLAIN JSON
    """A write is a DML statement or a plan that modifies a table, even behind a CTE."""
    first = mask(statement).casefold().lstrip().split(None, 1)[0] if statement.strip() else ""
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


def mask(sql: str) -> str:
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


def check_plan(plan: Any, allowed_tables: frozenset[str]) -> None:  # noqa: ANN401 — EXPLAIN JSON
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
