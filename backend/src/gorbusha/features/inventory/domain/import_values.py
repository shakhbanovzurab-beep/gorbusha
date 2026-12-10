"""Reading prices, stock, storage size, colour and origin out of price-list text."""

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from gorbusha.features.inventory.domain.import_columns import cell_text

PRICE_NOISE = re.compile(r"[₽$€]|руб\.?|р\.?|rub", re.IGNORECASE)
NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
SPACES = re.compile(r"[\s\u00a0]+")
FLAG = re.compile(r"[\U0001F1E6-\U0001F1FF]{2}")
TRUE_WORDS = frozenset({"да", "есть", "вналичии", "yes", "true", "+"})
FALSE_WORDS = frozenset({"нет", "no", "false", "-", "0"})
MEMORY_TOKEN = re.compile(r"(?<!\d)(\d{1,4})\s*(gb|гб|tb|тб)\b", re.IGNORECASE)
COUNTRIES = {
    "AE": "ОАЭ", "AU": "Австралия", "CA": "Канада", "CN": "Китай", "DE": "Германия",
    "EG": "Египет", "ES": "Испания", "EU": "Европа", "FR": "Франция", "GB": "Великобритания",
    "HK": "Гонконг", "IL": "Израиль", "IN": "Индия", "IT": "Италия", "JP": "Япония",
    "KR": "Корея", "KZ": "Казахстан", "MY": "Малайзия", "PL": "Польша", "RU": "Россия",
    "SA": "Саудовская Аравия", "SG": "Сингапур", "TH": "Таиланд", "TR": "Турция",
    "US": "США", "VN": "Вьетнам", "ZA": "ЮАР",
}  # fmt: skip


def normalize_sku(sku: str) -> str:
    """The key a price-list row and a stored product are matched by."""
    return sku.strip().casefold()


def parse_money(value: object) -> Decimal | None:
    """A positive price from text or a number, or a refusal marker."""
    text = cell_text(value)
    if not text:
        return None
    cleaned = PRICE_NOISE.sub("", text)
    cleaned = SPACES.sub("", cleaned).replace(",", ".")
    match = NUMBER.search(cleaned)
    if match is None:
        raise ValueError(text)
    try:
        amount = Decimal(match.group(0))
    except InvalidOperation as error:
        raise ValueError(text) from error
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def parse_stock(value: object) -> int:
    """A whole non-negative quantity; "in stock" is one and "out of stock" is zero."""
    text = cell_text(value)
    if not text:
        return 0
    key = SPACES.sub("", text.casefold())
    if key in TRUE_WORDS:
        return 1
    if key in FALSE_WORDS:
        return 0
    match = NUMBER.search(text)
    if match is None:
        return 0
    try:
        return max(0, int(Decimal(match.group(0).replace(",", "."))))
    except InvalidOperation, ValueError:
        return 0


def flag_country(text: str) -> str:
    """The country named by a flag emoji in the text, or the empty string."""
    found = FLAG.search(text)
    if found is None:
        return ""
    code = "".join(chr(ord(letter) - 0x1F1E6 + 65) for letter in found.group(0))
    return COUNTRIES.get(code, code)


def memory_of(name: str) -> str:
    """The storage size written in the product's name, normalised to "128 GB"."""
    matches = list(MEMORY_TOKEN.finditer(name))
    if not matches:
        return ""
    last = matches[-1]
    unit = "ТБ" if last.group(2).casefold() in {"tb", "тб"} else "ГБ"
    return f"{int(last.group(1))} {unit}"


def color_of(name: str) -> str:
    """The colour written after the storage size and before any parentheses."""
    matches = list(MEMORY_TOKEN.finditer(name))
    if not matches:
        return ""
    tail = name[matches[-1].end() :].strip(" -,")
    return tail.split("(", 1)[0].strip()[:80]
