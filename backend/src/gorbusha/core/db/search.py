"""SQL predicates for the shared platform search.

Each query word must occur in at least one of the given fields, in any of its spellings:
the word itself, its Russian/English transliteration, a product alias or a shortened form.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from sqlalchemy import ColumnElement, and_, false, or_, true

from gorbusha.core.search import search_patterns, search_terms

Field = Any


def term_condition(column: Field, term: str) -> ColumnElement[bool]:
    """The word occurs in one field in any spelling."""
    return or_(*(column.ilike(pattern, escape="\\") for pattern in search_patterns(term)))


def search_condition(
    text: str | None, fields: Callable[[str], ColumnElement[bool]]
) -> ColumnElement[bool]:
    """All query words match; an empty query imposes no restriction."""
    if text is None or not text.strip():
        return true()
    terms = search_terms(text)
    if not terms:
        return false()
    return and_(*(fields(term) for term in terms))


def fields_condition(columns: Sequence[Field], text: str | None) -> ColumnElement[bool]:
    """All query words occur somewhere across the given fields."""
    if text is None or not text.strip():
        return true()
    return search_condition(
        text, lambda term: or_(*(term_condition(column, term) for column in columns))
    )
