"""Amounts and currencies as suppliers print them, in any locale.

A price cell may be a number, `12 990 ₽`, `1,299.00`, `1.299,00`, `$1,299`, `1'299.-` or
`12.990`. Thousands and decimal separators are told apart by position and count: the last
of two different separators is the decimal one; a single separator followed by exactly three
digits groups thousands, since no price list quotes tenths of a kopeck or a cent. A cell
with words left after the currency is not an amount.
"""

import re
from decimal import Decimal, InvalidOperation
from typing import Final

from gorbusha.features.catalog.domain.price_intake.sheets import CellValue, clean_text

# Символы и слова валют: код ISO по тому, что напечатано рядом с суммой.
CURRENCY_WORDS: Final = (
    ("RUB", ("₽", "руб.", "руб", "рублей", "рубля", "р.", "rub", "rur")),
    ("USD", ("$", "usd", "us$", "долл.", "долл", "dollars", "dollar")),
    ("EUR", ("€", "eur", "евро", "euro")),
    ("CNY", ("¥", "cny", "rmb", "юаней", "юань", "yuan")),
    ("KZT", ("₸", "kzt", "тенге")),
    ("AED", ("aed", "дирхам")),
    ("BYN", ("byn", "бел. руб", "бел.руб")),
    ("UAH", ("₴", "uah", "грн")),
)


def _token(word: str) -> str:
    # Слово валюты — целым словом: «rub» не находится в «rubber», «р.» — в «пр.».
    before = r"(?<![^\W\d_])" if word[0].isalpha() else ""
    after = r"(?![^\W\d_])" if word[-1].isalpha() else ""
    return f"{before}{re.escape(word)}{after}"


CURRENCY_TOKEN: Final = re.compile(
    "|".join(
        _token(word)
        for word in sorted((w for _, words in CURRENCY_WORDS for w in words), key=len, reverse=True)
    ),
    re.IGNORECASE,
)
CODE_OF: Final = {word: code for code, words in CURRENCY_WORDS for word in words}
GROUPING: Final = re.compile(r"[\s'’`]")
NUMBER: Final = re.compile(r"^\d[\d.,]*$")
TAIL: Final = re.compile(r"[.,]-$|[.,]—$")
MAX_AMOUNT: Final = Decimal(1_000_000_000)


def currency_in(text: str) -> str | None:
    """The ISO code of the first currency printed in the text, or None."""
    match = CURRENCY_TOKEN.search(clean_text(text))
    if match is None:
        return None
    return CODE_OF.get(match.group(0).casefold())


def parse_money(value: CellValue) -> tuple[Decimal, str | None] | None:
    """A cell that is only an amount, with the currency printed next to it."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float, Decimal)):
        amount = _bounded(Decimal(str(value)))
        return None if amount is None else (amount, None)
    if not isinstance(value, str):
        return None
    text = clean_text(value)
    currency = currency_in(text)
    stripped = CURRENCY_TOKEN.sub(" ", text)
    number = TAIL.sub("", GROUPING.sub("", stripped)).strip()
    if not number or not NUMBER.fullmatch(number):
        return None
    amount = _bounded(_decimal(number))
    return None if amount is None else (amount, currency)


def parse_amount(value: CellValue) -> Decimal | None:
    """A cell that is only an amount; its currency is left to the caller."""
    parsed = parse_money(value)
    return None if parsed is None else parsed[0]


def _decimal(number: str) -> Decimal | None:
    dots, commas = number.count("."), number.count(",")
    if dots and commas:
        normalized = _mixed(number)
    elif dots or commas:
        normalized = _single(number, "." if dots else ",")
    else:
        normalized = number
    if normalized is None:
        return None
    try:
        return Decimal(normalized)
    except InvalidOperation:
        return None


def _mixed(number: str) -> str | None:
    """`1,299.00` or `1.299,00`: the last separator is the decimal one."""
    decimal_mark = "." if number.rfind(".") > number.rfind(",") else ","
    grouping = "," if decimal_mark == "." else "."
    whole, _, fraction = number.rpartition(decimal_mark)
    if decimal_mark in whole or not _grouped(whole, grouping):
        return None
    return f"{whole.replace(grouping, '')}.{fraction}"


def _single(number: str, mark: str) -> str | None:
    """`12,5` is a fraction; `12.990` and `1,299,000` group thousands."""
    whole, _, fraction = number.rpartition(mark)
    grouped = number.count(mark) > 1 or (len(fraction) == 3 and whole.strip("0") != "")
    if not grouped:
        return f"{whole}.{fraction}"
    return number.replace(mark, "") if _grouped(number, mark) else None


def _grouped(number: str, mark: str) -> bool:
    """Whether the separators group the digits by thousands: `1,299,000`, not `1,2,3`."""
    head, *groups = number.split(mark)
    return 1 <= len(head) <= 3 and all(len(group) == 3 for group in groups) if groups else True


def _bounded(amount: Decimal | None) -> Decimal | None:
    if amount is None or not amount.is_finite() or amount <= 0 or amount >= MAX_AMOUNT:
        return None
    return amount
