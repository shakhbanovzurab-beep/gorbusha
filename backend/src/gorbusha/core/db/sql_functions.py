"""The functions the safe SQL subset may call: a closed list, not a list of forbidden ones.

PostgreSQL has functions that run SQL given to them as text (`query_to_xml_and_xmlschema`,
`ts_rewrite`, `ts_stat`), change the session's settings and so its account
(`set_config`), or belong to a slice and read past row-level security. Such a function
hides tables from the statement's plan, so the table check does not see them, and a list
of forbidden names is always one name short. A call of anything not listed here is
refused: a new function is added after reading what it does.

The words before a parenthesis are read as PostgreSQL's own lexer reads them. A name is not
a call where the grammar cannot have one: an alias after `AS`, the table of an
`INSERT INTO`, a `WITH` name with its columns.
"""

import re
from typing import Final

ALLOWED_FUNCTIONS: Final = frozenset(
    {
        # Агрегаты и окна.
        "count", "sum", "avg", "min", "max", "string_agg", "array_agg", "json_agg", "jsonb_agg",
        "json_object_agg", "jsonb_object_agg", "bool_and", "bool_or", "every", "any_value",
        "stddev", "stddev_pop", "stddev_samp", "variance", "var_pop", "var_samp", "corr",
        "covar_pop", "covar_samp", "regr_slope", "regr_intercept", "regr_r2", "regr_count",
        "percentile_cont", "percentile_disc", "mode", "grouping", "row_number", "rank",
        "dense_rank", "percent_rank", "cume_dist", "ntile", "lag", "lead", "first_value",
        "last_value", "nth_value",
        # Числа.
        "abs", "ceil", "ceiling", "floor", "round", "trunc", "sign", "sqrt", "cbrt", "power",
        "exp", "ln", "log", "log10", "mod", "div", "gcd", "lcm", "random", "width_bucket",
        "greatest", "least", "coalesce", "nullif",
        # Текст.
        "lower", "upper", "initcap", "length", "char_length", "character_length", "octet_length",
        "trim", "ltrim", "rtrim", "btrim", "substr", "substring", "position", "strpos", "left",
        "right", "lpad", "rpad", "repeat", "replace", "translate", "reverse", "split_part",
        "concat", "concat_ws", "format", "overlay", "normalize", "starts_with", "ascii", "chr",
        "md5", "regexp_replace", "regexp_match", "regexp_matches", "regexp_count", "regexp_like",
        "regexp_substr", "regexp_instr", "regexp_split_to_array", "string_to_array",
        "array_to_string", "similarity", "word_similarity", "to_char", "to_number", "to_tsvector",
        "to_tsquery", "plainto_tsquery", "phraseto_tsquery", "websearch_to_tsquery", "ts_rank",
        # Время.
        "now", "clock_timestamp", "statement_timestamp", "transaction_timestamp", "date_trunc",
        "date_part", "date_bin", "extract", "age", "to_date", "to_timestamp", "make_date",
        "make_time", "make_timestamp", "make_timestamptz", "make_interval", "justify_days",
        "justify_hours", "justify_interval", "isfinite", "current_time", "current_timestamp",
        "localtime", "localtimestamp",
        # Массивы, JSON, идентификаторы, ряды.
        "unnest", "cardinality", "array_length", "array_lower", "array_upper", "array_ndims",
        "array_position", "array_positions", "array_append", "array_prepend", "array_cat",
        "array_remove", "array_replace", "to_json", "to_jsonb", "row_to_json",
        "json_build_object", "jsonb_build_object", "json_build_array", "jsonb_build_array",
        "json_array_length", "jsonb_array_length", "json_array_elements", "jsonb_array_elements",
        "json_array_elements_text", "jsonb_array_elements_text", "json_each", "jsonb_each",
        "json_each_text", "jsonb_each_text", "json_object_keys", "jsonb_object_keys",
        "json_extract_path", "jsonb_extract_path", "json_extract_path_text",
        "jsonb_extract_path_text", "json_typeof", "jsonb_typeof", "jsonb_set", "jsonb_insert",
        "json_strip_nulls", "jsonb_strip_nulls", "jsonb_pretty", "jsonb_path_exists",
        "jsonb_path_query", "jsonb_path_query_array", "jsonb_path_query_first",
        "gen_random_uuid", "uuidv4", "uuidv7", "generate_series",
    }
)  # fmt: skip
# Слова грамматики, за которыми скобка — не вызов: списки, подзапросы, размеры типов.
GRAMMAR_WORDS: Final = frozenset(
    {
        "select", "from", "where", "having", "limit", "offset", "fetch", "first", "next", "with",
        "recursive", "materialized", "union", "intersect", "except", "all", "distinct", "on",
        "using", "join", "lateral", "only", "group", "order", "by", "sets", "cube", "rollup",
        "over", "partition", "within", "filter", "tablesample", "system", "bernoulli",
        "in", "not", "and", "or", "is", "like", "ilike", "to", "between", "symmetric", "escape",
        "exists", "any", "some", "overlaps", "case", "when", "then", "else", "as", "values",
        "row", "array", "set", "returning", "conflict", "default", "cast", "interval",
        "numeric", "decimal", "dec", "char", "character", "varchar", "varying", "bit", "time",
        "timetz", "timestamp", "timestamptz", "float",
    }
)  # fmt: skip
# Идентификатор — как его читает лексер PostgreSQL: любой символ вне ASCII — его часть.
NAME: Final = re.compile(r"[A-Za-z_\u0080-\U0010ffff][A-Za-z0-9_$\u0080-\U0010ffff]*")
_QUALIFIER: Final = re.compile(rf"(?:{NAME.pattern})\s*\.\s*\Z")
_LAST_WORD: Final = re.compile(rf"({NAME.pattern})\s*\Z")
# `имя (колонки) AS (SELECT …` — запрос в WITH: у вызова функции такого продолжения нет.
_COMMON_TABLE: Final = re.compile(
    rf"\s*\(\s*{NAME.pattern}(?:\s*,\s*{NAME.pattern})*\s*\)\s*as\s*"
    r"(?:(?:not\s+)?materialized\s*)?\(\s*"
    r"(?:(?:select|with|insert|update|delete)\b|values\s*\()",
    re.IGNORECASE,
)


def unlisted_call(masked: str) -> str | None:
    """The first function the statement calls that the list does not have; None when all are.

    `masked` is the statement with its string literals blanked, so a name inside a string
    is not a call and a call cannot hide in one.
    """
    for match in NAME.finditer(masked):
        name = match.group(0).lower()
        if name in ALLOWED_FUNCTIONS or name in GRAMMAR_WORDS:
            continue
        rest = masked[match.end() :]
        if not rest.lstrip().startswith("("):
            continue
        if not _is_label(masked[: match.start()]) and _COMMON_TABLE.match(rest) is None:
            return name
    return None


def _is_label(before: str) -> bool:
    """Whether the grammar has a label here: `AS name (columns)` or `INTO table (columns)`."""
    previous = _LAST_WORD.search(before)
    if previous is not None and previous.group(1).lower() == "as":
        return True
    table = _LAST_WORD.search(_QUALIFIER.sub("", before))
    return table is not None and table.group(1).lower() == "into"
