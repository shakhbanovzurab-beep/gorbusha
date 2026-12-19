"""Relevant matching of a search phrase over weighted text fields."""

from __future__ import annotations

from collections.abc import Sequence

from gorbusha.core.search_text import normalize_text, search_terms, search_variants, tokenize

_EXACT = 100
_PREFIX = 80
_SUBSTRING = 60
_FIELD_SUBSTRING = 55
_FUZZY = 30
_EXACT_PHRASE = 40
_PREFIX_PHRASE = 20
_WORD_PHRASE = 10
_INSIDE_PHRASE = 5


def _distance_within(left: str, right: str, limit: int) -> bool:
    """Whether two words are within `limit` edits, with adjacent swaps counted once."""
    if abs(len(left) - len(right)) > limit:
        return False
    previous_previous: list[int] | None = None
    previous = list(range(len(right) + 1))
    for index, char in enumerate(left, 1):
        current = [index]
        for offset, other in enumerate(right, 1):
            value = min(
                previous[offset] + 1,
                current[offset - 1] + 1,
                previous[offset - 1] + (char != other),
            )
            if (
                previous_previous is not None
                and index > 1
                and offset > 1
                and char == right[offset - 2]
                and left[index - 2] == other
            ):
                value = min(value, previous_previous[offset - 2] + 1)
            current.append(value)
        previous_previous, previous = previous, current
    return previous[-1] <= limit


def _fuzzy_score(variant: str, words: tuple[str, ...]) -> int:
    if len(variant) < 5 or variant.isdigit():
        return 0
    limit = 1 if len(variant) < 8 else 2
    for word in words:
        if abs(len(word) - len(variant)) > limit or not word.isalpha():
            continue
        if _distance_within(variant, word, limit):
            return _FUZZY if limit == 1 else _FUZZY - 5
    return 0


def _term_field_score(term: str, normalized: str, words: tuple[str, ...]) -> int:
    best = 0
    for variant in search_variants(term):
        for word in words:
            if word == variant:
                return _EXACT
            if len(variant) >= 2:
                if word.startswith(variant):
                    best = max(best, _PREFIX)
                elif variant in word:
                    best = max(best, _SUBSTRING)
        if (len(variant) >= 2 or not variant.isalnum()) and variant in normalized:
            best = max(best, _FIELD_SUBSTRING)
        if best < _FUZZY:
            best = max(best, _fuzzy_score(variant, words))
    return best


def _phrase_forms(query: str, terms: tuple[str, ...]) -> tuple[str, ...]:
    forms = {normalize_text(" ".join(tokenize(query))), " ".join(terms)}
    if len(terms) == 1:
        forms.update(search_variants(terms[0]))
    return tuple(form for form in forms if form)


def _phrase_bonus(normalized: str, forms: tuple[str, ...]) -> int:
    best = _INSIDE_PHRASE if any(form in normalized for form in forms) else 0
    for phrase in forms:
        if normalized == phrase:
            return _EXACT_PHRASE
        if normalized.startswith(phrase):
            best = max(best, _PREFIX_PHRASE)
        elif f" {phrase}" in f" {normalized}":
            best = max(best, _WORD_PHRASE)
    return best


def _weight_at(index: int, weights: Sequence[int] | None) -> int:
    if weights is not None and index < len(weights):
        return weights[index]
    if index == 0:
        return 10
    return 6 if index == 1 else 4


def search_score(
    query: str, fields: Sequence[str | None], weights: Sequence[int] | None = None
) -> int:
    """How well `fields` answer `query`; zero means no match, empty query matches calmly."""
    terms = search_terms(query)
    if not terms:
        return 1
    prepared: list[tuple[str, tuple[str, ...], int]] = []
    for index, raw in enumerate(fields):
        if not raw:
            continue
        normalized = normalize_text(raw)
        prepared.append((normalized, tokenize(raw), _weight_at(index, weights)))
    if not prepared:
        return 0
    total = 0
    for term in terms:
        best = 0
        for normalized, words, weight in prepared:
            score = _term_field_score(term, normalized, words)
            if score:
                best = max(best, score * weight)
        if not best:
            return 0
        total += best
    forms = _phrase_forms(query, terms)
    bonus = max(
        (_phrase_bonus(normalized, forms) * weight for normalized, _, weight in prepared),
        default=0,
    )
    return total + bonus


def matches_search(
    query: str, fields: Sequence[str | None], weights: Sequence[int] | None = None
) -> bool:
    """Whether every word of the query is found in the fields."""
    return search_score(query, fields, weights) > 0
