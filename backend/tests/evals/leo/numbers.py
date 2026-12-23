"""Numbers in an answer, whatever the language writes them in, and whether they are grounded.

A figure may come as `1 311 300`, `1.311.300,00`, `1,311,300`, `13,11,300`, `1,3 million` or in
Arabic digits; a token keeps every value it may mean. A number of an answer is grounded when a
tool of the conversation or the question gave it, or when one step of arithmetic over two such
numbers makes it: a difference, a sum, a product, a ratio, a percentage or a relative change.
"""

import contextlib
import json
import re
import unicodedata
from bisect import bisect_left
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from itertools import accumulate
from typing import Final

SPACES: Final = " \u00a0\u202f\u2009"
GROUPED: Final = re.compile(
    rf"\d{{1,3}}(?:[{SPACES}.,'’٬]\d{{3}})+(?:[.,٫]\d{{1,2}})?(?![\d])"
    r"|\d{1,2}(?:,\d{2})+,\d{3}(?:\.\d{1,2})?(?!\d)"
    r"|\d+(?:[.,٫]\d+)?"
)
# `3.48` — не дата: месяца 48 нет; `3.12%` и `3.12 ₽` — тоже не дата.
DATE: Final = re.compile(
    r"\b\d{4}-\d{2}-\d{2}(?:T[\d:.+Z]*)?|\b\d{1,2}[./]\d{1,2}[./]\d{2,4}\b"
    r"|\b(?:0?[1-9]|[12]\d|3[01])[./](?:0[1-9]|1[0-2])\b(?!\d|[.,]\d|\s*[%₽$€])"
    r"|\b\d{1,2}:\d{2}\b(?!\d|[.,]\d)"
)
SCALES: Final = (1, 1_000, 10_000, 1_000_000)
YEARS: Final = range(2024, 2029)
# Целые до 31 — дни, места в списке, длина периода: их выдумать нельзя, их считают.
SMALL: Final = 31
EPSILON: Final = 1e-6
# «4,5 млн» — это 4 466 600, а «4 заказа» — нет: округление крупнее 5 % сумму не называет.
ROUNDED: Final = 0.05


@dataclass(frozen=True, slots=True)
class Token:
    """One written number: the values it may mean and the digits it kept after the point."""

    text: str
    values: tuple[float, ...]
    parts: tuple[float, ...] = ()
    decimals: int = 0

    def says(self, expected: float) -> bool:
        """Whether the token is the expected value, exactly or rounded as written."""
        for value in self.values:
            for scale in SCALES:
                if scale > 1 and expected < scale:
                    continue
                slack = 0.5 * scale * 10.0**-self.decimals if scale > 1 or self.decimals else 0.5
                if scale > 1 and slack > ROUNDED * expected:
                    continue
                exact = scale == 1 and self.decimals == 0 and float(expected).is_integer()
                if abs(value * scale - expected) <= (EPSILON if exact else slack + EPSILON):
                    return True
        return False


def latin_digits(text: str) -> str:
    """The text with every script's digits as 0-9."""
    return "".join(
        str(unicodedata.digit(sign)) if sign.isdigit() and not sign.isascii()
        and unicodedata.digit(sign, None) is not None and unicodedata.category(sign) == "Nd"
        else sign for sign in text
    )  # fmt: skip


def token_of(written: str) -> Token:
    """What a written number may mean."""
    marks = [sign for sign in written if not sign.isdigit()]
    if not marks:
        return Token(written, (float(written),))
    last = max(written.rfind(sign) for sign in set(marks))
    head, tail = written[:last], written[last + 1 :]
    whole = re.sub(r"\D", "", written)
    decimal = float(f"{re.sub(r'\D', '', head)}.{tail}")
    if written[last] in SPACES or written[last] in "'’٬":
        parts = tuple(float(part) for part in re.split(rf"[{SPACES}]", written) if part.isdigit())
        return Token(written, (float(whole),), parts)
    if len(tail) == 3 and len(marks) > 1 and len(set(marks)) == 1:
        return Token(written, (float(whole),))
    if len(tail) == 3:
        # `1.234` — и тысяча двести тридцать четыре, и одна целая с дробью.
        return Token(written, (float(whole), decimal))
    return Token(written, (decimal,), decimals=len(tail))


def tokens_in(text: str) -> list[Token]:
    """Every number written in the text, dates left out."""
    plain = DATE.sub(" ", latin_digits(text))
    return [token_of(found.group()) for found in GROUPED.finditer(plain)]


def says(text: str, expected: float) -> bool:
    """Whether the text gives the expected number."""
    wanted = abs(expected)
    return any(
        token.says(wanted) or any(abs(part - wanted) < EPSILON for part in token.parts)
        for token in tokens_in(text)
    )


def states(text: str, value: float) -> bool:
    """Whether the text writes exactly this number: the check of a known wrong one."""
    return any(abs(found - value) < EPSILON for t in tokens_in(text) for found in t.values)


def ungrounded(answer: str, sources: Iterable[str]) -> list[str]:
    """Numbers of the answer that neither a source gave nor one step of arithmetic makes."""
    texts = tuple(sources)
    given = {
        abs(value)
        for text in texts
        for token in tokens_in(text)
        for value in (*token.values, *token.parts)
    }
    known = sorted(given | {total for text in texts for total in column_totals(text)})
    return [token.text for token in tokens_in(answer) if not _grounded(token, known)]


def own_arithmetic(answer: str, sources: Iterable[str]) -> list[str]:
    """Numbers of the answer no source wrote down, right or wrong: the model worked them out."""
    texts = tuple(sources)
    given = {
        abs(value)
        for text in texts
        for token in tokens_in(text)
        for value in (*token.values, *token.parts)
    }
    known = sorted(given | {float(len(rows)) for text in texts for rows in _rows_of(text)})
    return [token.text for token in tokens_in(answer) if not _grounded(token, known, steps=0)]


def column_totals(text: str) -> set[float]:
    """The total, count and running totals of every numeric column of a tool's rows."""
    totals: set[float] = set()
    for rows in _rows_of(text):
        totals.add(float(len(rows)))
        for column in {key for row in rows for key in row}:
            values = [_number(row.get(column)) for row in rows]
            totals.update(accumulate(value for value in values if value is not None))
    return {abs(total) for total in totals}


def _rows_of(text: str) -> Iterator[list[dict[str, object]]]:
    """Every list of objects in the results of a text, one result a line."""
    for line in text.splitlines():
        if line.startswith("{"):
            with contextlib.suppress(json.JSONDecodeError):
                yield from _tables(json.loads(line))


def _tables(value: object) -> Iterator[list[dict[str, object]]]:
    """Every list of objects inside a tool's result."""
    if isinstance(value, dict):
        for inner in value.values():
            yield from _tables(inner)
    elif isinstance(value, list) and value and all(isinstance(row, dict) for row in value):
        yield value
        for row in value:
            yield from _tables(row)


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        return None
    try:
        return float(value)
    except ValueError:
        return None


def _grounded(token: Token, known: Sequence[float], steps: int = 1) -> bool:
    if token.parts and all(_plain(part) or _has(known, part, 0.5) for part in token.parts):
        return True
    if any(_plain(value) for value in token.values):
        return True
    slack = 0.5 * 10.0**-token.decimals
    for value in token.values:
        for scale in SCALES:
            wide = slack * scale if scale > 1 else max(slack, 0.5 if token.decimals == 0 else 0)
            if scale > 1 and slack > ROUNDED * value:
                continue
            if _has(known, value * scale, wide) or (steps and _derived(value * scale, wide, known)):
                return True
    return False


def _plain(value: float) -> bool:
    return float(value).is_integer() and (value <= SMALL or value in YEARS or value in (60, 90))


def _has(known: Sequence[float], value: float, slack: float) -> bool:
    at = bisect_left(known, value - slack - EPSILON)
    return at < len(known) and known[at] <= value + slack + EPSILON


def _derived(value: float, slack: float, known: Sequence[float]) -> bool:
    """One step from two known numbers; the slack follows the operation."""
    for one in known:
        if _has(known, value + one, slack) or _has(known, abs(value - one), slack):
            return True
        if one < EPSILON:
            continue
        if _has(known, value / one, slack / one) or _has(known, value * one, slack * one):
            return True
        # Доля и относительное изменение в процентах.
        if value <= 1_000 and (
            _has(known, value * one / 100, slack * one / 100)
            or _has(known, one * (1 + value / 100), slack * one / 100)
            or (value < 100 and _has(known, one * (1 - value / 100), slack * one / 100))
        ):
            return True
    return False
