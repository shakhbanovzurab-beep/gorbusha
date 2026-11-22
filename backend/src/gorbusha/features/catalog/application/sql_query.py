"""The restricted catalogue SQL (G1.6): a small grammar, never raw SQL to the database.

`SELECT <columns|*> FROM products [WHERE <condition> [AND ...]]
[ORDER BY <column> [ASC|DESC]] [LIMIT n]`
with one table, no functions, joins, subqueries or semicolon. The account predicate is
injected by the runner, so the query can only see the supplier's own catalogue.
"""

import re
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, Select, func, select
from sqlalchemy.orm import aliased

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.infrastructure.records import (
    CatalogProduct,
    MarketListing,
    ProductOffer,
    Vendor,
)

MAX_ROWS = 1000
MAX_LENGTH = 4000
TOKEN = re.compile(
    r"\s*(?:(?P<string>'(?:[^']|'')*')|(?P<number>-?\d+(?:\.\d+)?)"
    r"|(?P<ident>[A-Za-z_][A-Za-z0-9_]*)|(?P<op><=|>=|!=|=|<|>)|(?P<comma>,)|(?P<star>\*))"
)
TEXT_COLUMNS = frozenset({"name", "brand", "category", "best_supplier", "country"})
NUMBER_COLUMNS = frozenset(
    {"best_price", "offers_count", "stock", "markup", "sale_price", "margin"}
)
DATE_COLUMNS = frozenset({"updated_at"})
COLUMNS = TEXT_COLUMNS | NUMBER_COLUMNS | DATE_COLUMNS
DEFAULT_ORDER = "updated_at"


class SqlRefusalError(ValueError):
    """The statement is outside the grammar; the route renders the message, not a trace."""


@dataclass(frozen=True, slots=True)
class Condition:
    """One `column op value` predicate."""

    column: str
    operator: str
    value: str | Decimal | datetime


@dataclass(frozen=True, slots=True)
class SqlQuery:
    """The parsed statement."""

    columns: tuple[str, ...]
    conditions: tuple[Condition, ...]
    order: str
    descending: bool
    limit: int


@dataclass(frozen=True, slots=True)
class SqlAnswer:
    """What the catalogue SQL returns, including a readable refusal."""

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
            query = parse(sql)
            columns, statement = _statement(query, org_id)
        except SqlRefusalError as refusal:
            return SqlAnswer([], [], str(refusal), _elapsed(started))
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            try:
                result = await session.execute(statement)
                rows = [list(row) for row in result.all()]
            except Exception:  # noqa: BLE001 — a refused query never leaks the statement
                return SqlAnswer([], [], "query_failed", _elapsed(started))
        return SqlAnswer(columns, rows, None, _elapsed(started))


def _elapsed(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


def parse(sql: str) -> SqlQuery:
    """Parse the restricted grammar; `SqlRefusalError` names what is outside it."""
    if len(sql) > MAX_LENGTH:
        raise SqlRefusalError("statement_too_long")
    tokens = _tokens(sql)
    if not tokens or tokens[0].casefold() != "select":
        raise SqlRefusalError("select_expected")
    columns, position = _columns(tokens, 1)
    position = _from(tokens, position)
    conditions: list[Condition] = []
    if position < len(tokens) and tokens[position].casefold() == "where":
        conditions, position = _conditions(tokens, position + 1)
    order, descending, position = _order(tokens, position)
    limit, position = _limit(tokens, position)
    if position != len(tokens):
        raise SqlRefusalError("trailing_text")
    return SqlQuery(tuple(columns), tuple(conditions), order, descending, limit)


def _columns(tokens: Sequence[str], position: int) -> tuple[list[str], int]:
    if position < len(tokens) and tokens[position] == "*":
        return sorted(COLUMNS), position + 1
    columns: list[str] = []
    while position < len(tokens) and tokens[position].casefold() != "from":
        column = tokens[position].casefold()
        _column(column)
        columns.append(column)
        position += 1
        if position < len(tokens) and tokens[position] == ",":
            position += 1
            continue
        break
    if not columns:
        raise SqlRefusalError("from_expected")
    return columns, position


def _from(tokens: Sequence[str], position: int) -> int:
    if position >= len(tokens) or tokens[position].casefold() != "from":
        raise SqlRefusalError("from_expected")
    position += 1
    if position >= len(tokens) or tokens[position].casefold() != "products":
        raise SqlRefusalError("products_only")
    return position + 1


def _order(tokens: Sequence[str], position: int) -> tuple[str, bool, int]:
    if position >= len(tokens) or tokens[position].casefold() != "order":
        return DEFAULT_ORDER, True, position
    position += 1
    if position >= len(tokens) or tokens[position].casefold() != "by":
        raise SqlRefusalError("by_expected")
    position += 1
    if position >= len(tokens):
        raise SqlRefusalError("order_column_expected")
    order = tokens[position].casefold()
    _column(order)
    position += 1
    descending = False
    if position < len(tokens) and tokens[position].casefold() in {"asc", "desc"}:
        descending = tokens[position].casefold() == "desc"
        position += 1
    return order, descending, position


def _limit(tokens: Sequence[str], position: int) -> tuple[int, int]:
    if position >= len(tokens) or tokens[position].casefold() != "limit":
        return MAX_ROWS, position
    position += 1
    if position >= len(tokens) or not tokens[position].isdigit():
        raise SqlRefusalError("limit_number")
    limit = int(tokens[position])
    if not 1 <= limit <= MAX_ROWS:
        raise SqlRefusalError("limit_range")
    return limit, position + 1


def _conditions(tokens: Sequence[str], position: int) -> tuple[list[Condition], int]:
    found: list[Condition] = []
    while position < len(tokens):
        column = tokens[position].casefold()
        if column in {"order", "limit"}:
            break
        _column(column)
        position += 1
        if position >= len(tokens) or tokens[position] not in {
            "=",
            "!=",
            "<",
            "<=",
            ">",
            ">=",
            "like",
        }:
            raise SqlRefusalError("operator_expected")
        operator = tokens[position].casefold()
        position += 1
        if position >= len(tokens):
            raise SqlRefusalError("value_expected")
        value = _value(tokens[position], column)
        position += 1
        found.append(Condition(column, operator, value))
        if position < len(tokens) and tokens[position].casefold() == "and":
            position += 1
            continue
        break
    return found, position


def _tokens(sql: str) -> list[str]:
    found: list[str] = []
    position = 0
    while position < len(sql):
        match = TOKEN.match(sql, position)
        if match is None:
            if sql[position:].strip():
                raise SqlRefusalError("token_unexpected")
            break
        found.append(next(value for value in match.groups() if value is not None))
        position = match.end()
    return found


def _column(name: str) -> None:
    if name not in COLUMNS:
        raise SqlRefusalError("column_unknown")


def _value(token: str, column: str) -> str | Decimal | datetime:
    if column in TEXT_COLUMNS:
        if not (token.startswith("'") and token.endswith("'")):
            raise SqlRefusalError("text_value_expected")
        return token[1:-1].replace("''", "'")
    if column in DATE_COLUMNS:
        raw = token[1:-1] if token.startswith("'") else token
        try:
            return datetime.fromisoformat(raw)
        except ValueError as error:
            raise SqlRefusalError("date_value_expected") from error
    try:
        return Decimal(token)
    except Exception as error:
        raise SqlRefusalError("number_value_expected") from error


def _statement(query: SqlQuery, org_id: UUID) -> tuple[list[str], Select[Any]]:
    best = aliased(ProductOffer)
    count = (
        select(func.count(ProductOffer.id))
        .where(ProductOffer.org_id == org_id, ProductOffer.product_id == CatalogProduct.id)
        .correlate(CatalogProduct)
        .scalar_subquery()
    )
    expressions = _expressions(best, count)
    selected = [expressions[column].label(column) for column in query.columns]
    statement = (
        select(*selected)
        .select_from(CatalogProduct)
        .join(MarketListing, MarketListing.product_id == CatalogProduct.id)
        .join(best, best.id == MarketListing.best_offer_id)
        .join(Vendor, Vendor.id == best.vendor_id)
        .where(CatalogProduct.org_id == org_id)
    )
    for condition in query.conditions:
        statement = _where(statement, expressions[condition.column], condition)
    column = expressions[query.order]
    statement = statement.order_by(column.desc() if query.descending else column.asc())
    return list(query.columns), statement.limit(query.limit)


def _expressions(
    best: Any,  # noqa: ANN401 — a SQLAlchemy alias
    count: ColumnElement[int],
) -> dict[str, Any]:
    return {
        "name": CatalogProduct.name,
        "brand": CatalogProduct.brand,
        "category": CatalogProduct.category,
        "best_price": MarketListing.purchase_price,
        "best_supplier": Vendor.name,
        "country": best.place_code,
        "offers_count": count,
        "stock": MarketListing.stock,
        "markup": (
            (MarketListing.sale_price - MarketListing.purchase_price)
            / func.nullif(MarketListing.purchase_price, 0)
            * 100
        ),
        "sale_price": MarketListing.sale_price,
        "margin": MarketListing.sale_price - MarketListing.purchase_price,
        "updated_at": MarketListing.updated_at,
    }


OPERATORS: dict[str, Callable[[ColumnElement[Any], object], ColumnElement[bool]]] = {
    "=": lambda column, value: column == value,
    "!=": lambda column, value: column != value,
    "<": lambda column, value: column < value,
    "<=": lambda column, value: column <= value,
    ">": lambda column, value: column > value,
    ">=": lambda column, value: column >= value,
}


def _where(
    statement: Select[Any],
    expression: ColumnElement[Any],
    condition: Condition,
) -> Select[Any]:
    if condition.operator == "like":
        return statement.where(expression.ilike(str(condition.value)))
    compare = OPERATORS[condition.operator]
    return statement.where(compare(expression, condition.value))
