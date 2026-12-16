"""Structured interpretation and relevance ranking of Telegram showcase queries."""

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from gorbusha.core.search import parse_search
from gorbusha.features.shop_bot.application.search_lexicon import (
    EXTRA_ALIASES,
    EXTRA_STOP,
    FILLER_RE,
    SUPER_TOKEN,
    SUPERPLURAL,
    SUPERSINGULAR,
)

_SPACE = r"[\s\u00a0\u202f]"
_NUMBER = rf"(?:(?:\d{{1,3}}(?:{_SPACE}\d{{3}})+|\d+)(?:[.,]\d+)?)"
_UNIT = r"(?:\s*(?P<{name}>тыс(?:яч[аи]?|\.)?|k|к))?"
_CURRENCY = r"(?:\s*(?:руб(?:лей|ля|ль)?\.?|₽|р\.?))?"
_MAX_RE = re.compile(
    rf"(?<![a-zа-я])(?:до|дешевле|не\s+дороже|не\s+более|не\s+выше|максимум|макс\.?|"
    rf"в\s+пределах|бюджет(?:\s+до)?|цен[аы]\s+до|стоимость\s+до)\s*"
    rf"(?P<value>{_NUMBER}){_UNIT.format(name='unit')}{_CURRENCY}(?![a-zа-я0-9])",
    re.IGNORECASE,
)
_MIN_RE = re.compile(
    rf"(?<![a-zа-я])(?:от|дороже|не\s+дешевле|не\s+менее|не\s+ниже|больше|минимум|"
    rf"мин\.?|начиная\s+с|цен[аы]\s+от|стоимость\s+от)\s*"
    rf"(?P<value>{_NUMBER}){_UNIT.format(name='unit')}{_CURRENCY}(?![a-zа-я0-9])",
    re.IGNORECASE,
)
_RANGE_RE = re.compile(
    rf"(?<![a-zа-я0-9])(?P<first>{_NUMBER})(?P<fu>тыс(?:яч[аи]?|\.)?|k|к)?\s*[-–—]\s*"
    rf"(?P<second>{_NUMBER})(?P<su>тыс(?:яч[аи]?|\.)?|k|к)?(?![a-zа-я0-9])",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class SearchPlan:
    """The structured meaning of one free-form buyer query."""

    raw: str
    tokens: tuple[str, ...]
    min_price: Decimal | None = None
    max_price: Decimal | None = None
    order: str = ""
    extreme: bool = False
    in_stock: bool = False


def parse_search_plan(value: str) -> SearchPlan:
    """Turn a phrase into price bounds, price intent and normalized search tokens."""
    normalized = " ".join(value.split()).casefold().replace("ё", "е")
    minimum, maximum, cleaned = _prices(normalized)
    cleaned = re.sub(r"(?<=\d)-(?=\d)", " ", FILLER_RE.sub(" ", cleaned))
    order, extreme = _extreme(normalized)
    parsed = parse_search(cleaned)
    tokens: list[str] = []
    for token in parsed.tokens:
        alias = EXTRA_ALIASES.get(token, token)
        if alias in EXTRA_STOP or SUPER_TOKEN.fullmatch(alias):
            continue
        if alias not in tokens:
            tokens.append(alias)
    return SearchPlan(
        raw=value,
        tokens=tuple(tokens),
        min_price=minimum,
        max_price=maximum,
        order=order,
        extreme=extreme,
        in_stock=bool(re.search(r"\b(?:в\s+наличии|наличии|наличие)\b", normalized)),
    )


def _prices(normalized: str) -> tuple[Decimal | None, Decimal | None, str]:
    text = normalized
    minimum = maximum = None
    min_unit = max_unit = False

    def take_max(match: re.Match[str]) -> str:
        nonlocal maximum, max_unit
        maximum = _amount(match.group("value"), match.group("unit"))
        max_unit = bool(match.group("unit"))
        return " "

    def take_min(match: re.Match[str]) -> str:
        nonlocal minimum, min_unit
        minimum = _amount(match.group("value"), match.group("unit"))
        min_unit = bool(match.group("unit"))
        return " "

    text = _MAX_RE.sub(take_max, text)
    text = _MIN_RE.sub(take_min, text)
    if minimum is not None and maximum is not None and min_unit != max_unit:
        if max_unit and minimum < Decimal("1000") and minimum * Decimal("1000") <= maximum:
            minimum *= Decimal("1000")
        elif min_unit and maximum < Decimal("1000") and maximum * Decimal("1000") >= minimum:
            maximum *= Decimal("1000")

    def take_range(match: re.Match[str]) -> str:
        nonlocal minimum, maximum
        first = _amount(match.group("first"), match.group("fu"))
        second = _amount(match.group("second"), match.group("su"))
        if match.group("fu") or match.group("su") or max(first, second) >= Decimal("1000"):
            minimum = first
            maximum = second
            return " "
        return match.group(0)

    text = _RANGE_RE.sub(take_range, text)
    return minimum, maximum, text


def _amount(raw: str, unit: str | None) -> Decimal:
    try:
        number = Decimal(re.sub(r"[\s\u00a0\u202f]", "", raw).replace(",", "."))
    except InvalidOperation:
        return Decimal("0")
    if unit:
        return number * Decimal("1000")
    return number


def _extreme(normalized: str) -> tuple[str, bool]:
    words = set(re.findall(r"[a-zа-я]+", normalized))
    singular = bool(words & SUPERSINGULAR)
    super_present = singular or bool(words & SUPERPLURAL) or "наиболее" in words
    expensive = any(word.startswith(("дорог", "премиальн", "дорогосто")) for word in words)
    cheap = any(word.startswith(("дешев", "бюджетн", "недорог")) for word in words)
    strongest = bool(
        re.search(
            r"\b(?:дороже\s+(?:всех|всего)|максимальн\w*\s+(?:цен\w*|стоимост\w*))\b", normalized
        )
    )
    cheapest = bool(
        re.search(
            r"\b(?:дешевле\s+(?:всех|всего)|минимальн\w*\s+(?:цен\w*|стоимост\w*))\b", normalized
        )
    )
    if strongest or (super_present and expensive):
        return "desc", strongest or singular
    if cheapest or (super_present and cheap):
        return "asc", cheapest or singular
    return "", False


def extreme_label(plan: SearchPlan) -> str:
    """The Russian title of an extreme price answer."""
    return "Самый дорогой товар" if plan.order == "desc" else "Самый дешёвый товар"
