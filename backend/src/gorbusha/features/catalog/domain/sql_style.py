"""The catalogue SQL's house style: PostgreSQL keywords and one clause per line.

Leo writes the console's SQL, so its text should read like the platform's style guide: ANSI/ISO
keywords in upper case, a new line before every major clause, and the statement's own string
literals untouched. The formatter is deliberately conservative — it changes keyword case and
whitespace only, never names, operators or literals — so a formatted statement means the same
thing to PostgreSQL.
"""

import re
from typing import Final

# Слова ANSI/ISO SQL и PostgreSQL, которые в запросах Лео пишутся заглавными. Имена таблиц,
# колонок и функций сюда не входят: регистр идентификатора не меняется.
KEYWORDS: Final[frozenset[str]] = frozenset(
    {
        "all", "and", "any", "as", "asc", "between", "both", "by", "case", "cast",
        "coalesce", "cross", "current_date", "current_time", "current_timestamp", "desc",
        "distinct", "else", "end", "except", "exists", "extract", "false", "fetch", "filter",
        "first", "following", "from", "full", "group", "having", "in", "inner", "intersect",
        "ilike", "interval", "is", "join", "last", "lateral", "left", "like", "limit", "natural",
        "not", "null", "nulls", "offset", "on", "only", "or", "order", "outer", "over",
        "partition", "preceding", "range", "recursive", "right", "row", "rows", "select",
        "similar", "some", "then", "true", "union", "unknown", "using", "values", "when",
        "where", "window", "with", "within",
    }
)  # fmt: skip
CLAUSES: Final = (
    "select", "from", "where", "group by", "order by", "having", "window", "limit", "offset",
    "union all", "union", "intersect", "except", "left join", "right join", "inner join",
    "full join", "cross join", "join",
)  # fmt: skip
CLAUSE = re.compile(
    r"(?<![\w.])(?:" + "|".join(re.escape(clause) for clause in CLAUSES) + r")\b",
    re.IGNORECASE,
)
WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_$]*")


def format_sql(sql: str) -> str:
    """The statement with upper-case keywords and a line break before each major clause.

    Only a statement that starts with SELECT or WITH is formatted; anything else is returned
    trimmed, because a fragment has no clauses to lay out. Single-quoted literals are copied
    verbatim, so their contents never become keywords.
    """
    clean = sql.strip()
    if not clean or _head(clean).casefold() not in {"select", "with"}:
        return clean
    masked, literals = _mask_literals(clean)
    upper = WORD.sub(_upper_keyword, masked)
    laid_out = CLAUSE.sub(lambda match: f"\n{match.group(0).upper()}", upper)
    laid_out = re.sub(r"[ \t]+\n", "\n", laid_out)
    return _restore(laid_out, literals).strip()


def _head(sql: str) -> str:
    match = WORD.search(sql)
    return "" if match is None else match.group(0)


def _upper_keyword(match: re.Match[str]) -> str:
    word = match.group(0)
    return word.upper() if word.casefold() in KEYWORDS else word


def _mask_literals(sql: str) -> tuple[str, list[str]]:
    """Blank single-quoted literals with placeholders, returning them for the restore."""
    found: list[str] = []
    out: list[str] = []
    position = 0
    while position < len(sql):
        char = sql[position]
        if char != "'":
            out.append(char)
            position += 1
            continue
        start = position
        position += 1
        while position < len(sql):
            if sql[position] == "'":
                if sql[position : position + 2] == "''":
                    position += 2
                    continue
                position += 1
                break
            position += 1
        found.append(sql[start:position])
        out.append(f"\x00{len(found) - 1}\x00")
    return "".join(out), found


def _restore(sql: str, literals: list[str]) -> str:
    return re.sub(r"\x00(\d+)\x00", lambda match: literals[int(match.group(1))], sql)
