"""Parsing of amounts, quantities, currencies and printed dates."""

import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Final

from gorbusha.features.catalog.domain.price_intake.amounts import currency_in, parse_amount
from gorbusha.features.catalog.domain.price_intake.enums import StockHint
from gorbusha.features.catalog.domain.price_intake.sheets import CellValue, clean_text

TRAILING_AMOUNT: Final = re.compile(
    r"(?<![\d.,])(?P<amount>\d{1,3}(?:[ \u00a0.,']\d{3})+(?:[.,]\d{1,2})?"
    r"|\d{3,}(?:[.,]\d{1,2})?)\s*(?:₽|руб\.?|р\.?|rub|usd|eur|\$|€)?\s*$",
    re.IGNORECASE,
)
MONTHS: Final = {
    "jan": 1,
    "january": 1,
    "янв": 1,
    "января": 1,
    "feb": 2,
    "february": 2,
    "фев": 2,
    "февраля": 2,
    "mar": 3,
    "march": 3,
    "мар": 3,
    "марта": 3,
    "apr": 4,
    "april": 4,
    "апр": 4,
    "апреля": 4,
    "may": 5,
    "мая": 5,
    "jun": 6,
    "june": 6,
    "июн": 6,
    "июня": 6,
    "jul": 7,
    "july": 7,
    "июл": 7,
    "июля": 7,
    "aug": 8,
    "august": 8,
    "авг": 8,
    "августа": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "сен": 9,
    "сентября": 9,
    "oct": 10,
    "october": 10,
    "окт": 10,
    "октября": 10,
    "nov": 11,
    "november": 11,
    "ноя": 11,
    "ноября": 11,
    "dec": 12,
    "december": 12,
    "дек": 12,
    "декабря": 12,
}
DAY_MONTH: Final = re.compile(r"^(?P<day>\d{1,2})\s+(?P<month>[^\W\d_]{3,})\.?$", re.IGNORECASE)
DOTTED: Final = re.compile(r"^(?P<day>\d{1,2})[./-](?P<month>\d{1,2})(?:[./-](?P<year>\d{2,4}))?$")
ISO_DATE: Final = re.compile(r"^(?P<year>\d{4})-(?P<month>\d{1,2})-(?P<day>\d{1,2})$")
DATE_PREFIX: Final = re.compile(r"^(?P<day>\d{1,2})\s+(?P<month>[^\W\d_]{3,})\.?\s+", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class StockValue:
    """A stock cell: a quantity, a meaning, or both."""

    quantity: int | None = None
    hint: StockHint = StockHint.UNKNOWN


def trailing_amount(text: str) -> tuple[str, Decimal] | None:
    """Split a line into its prefix and the price at its end."""
    cleaned = clean_text(text)
    match = TRAILING_AMOUNT.search(cleaned)
    if match is None:
        return None
    amount = parse_amount(match.group("amount"))
    if amount is None:
        return None
    return cleaned[: match.start()].strip(), amount


def parse_stock(value: CellValue) -> StockValue:
    """A stock cell, including `>5`, `no`, `on order` and a plain quantity."""
    if value is None or isinstance(value, bool):
        return StockValue()
    if isinstance(value, (int, float, Decimal)):
        quantity = int(value)
        return StockValue(
            max(quantity, 0), StockHint.IN_STOCK if quantity > 0 else StockHint.OUT_OF_STOCK
        )
    raw = clean_text(str(value))
    lowered = raw.casefold()
    digits = re.search(r"\d+", raw)
    if not raw:
        result = StockValue()
    elif lowered in {"нет", "-", "—", "0"}:
        result = StockValue(0, StockHint.OUT_OF_STOCK)
    elif "под заказ" in lowered or "предзаказ" in lowered or "preorder" in lowered:
        result = StockValue(None, StockHint.PREORDER)
    elif raw.startswith((">", "≥", "от ")) or raw.endswith("+"):
        hint = StockHint.IN_STOCK if digits is not None else StockHint.UNKNOWN
        result = StockValue(None, hint)
    elif digits is None:
        result = StockValue()
    else:
        quantity = int(digits.group())
        hint = StockHint.IN_STOCK if quantity > 0 else StockHint.OUT_OF_STOCK
        result = StockValue(quantity, hint)
    return result


def parse_currency(value: CellValue) -> str | None:
    """A three-letter currency code, or a recognised symbol or word."""
    if value is None or isinstance(value, bool):
        return None
    raw = clean_text(str(value))
    upper = raw.upper()
    if len(upper) == 3 and upper.isalpha() and upper.isascii():
        return upper
    return currency_in(raw)


def parse_date(value: CellValue, default_year: int) -> date | None:
    """A printed date: `18 Nov`, `18.11.26`, `2026-11-18` or a date cell."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if value is None or isinstance(value, (bool, int, float, Decimal)):
        return None
    raw = clean_text(str(value))
    for pattern in (DOTTED, ISO_DATE, DAY_MONTH):
        match = pattern.fullmatch(raw)
        if match is not None:
            return _date_of(match, default_year)
    return None


def split_date_prefix(text: str, default_year: int) -> tuple[date | None, str]:
    """Strip a leading `18 Nov` from an offer line and return the rest."""
    match = DATE_PREFIX.match(clean_text(text))
    if match is None:
        return None, text
    parsed = parse_date(match.group(0).strip(), default_year)
    if parsed is None:
        return None, text
    return parsed, text[match.end() :]


def _date_of(match: re.Match[str], default_year: int) -> date | None:
    year_text = match.groupdict().get("year")
    year = default_year if year_text is None else int(year_text)
    if year < 100:
        year += 2000
    month_text = match.group("month")
    month = int(month_text) if month_text.isdigit() else MONTHS.get(month_text.casefold())
    if month is None:
        return None
    try:
        return date(year, month, int(match.group("day")))
    except ValueError:
        return None
