"""A small shared parser for human search phrases: tokens and a price range."""

import re
from dataclasses import dataclass
from decimal import Decimal

PRICE = re.compile(
    r"(?:(?P<max>до|дешевле|не\s+дороже)\s*(?P<max_value>\d[\d\s]*)|"
    r"(?P<min>от|дороже)\s*(?P<min_value>\d[\d\s]*))",
    re.IGNORECASE,
)
STOP_WORDS = frozenset(
    {
        "а",
        "без",
        "в",
        "во",
        "все",
        "где",
        "для",
        "есть",
        "и",
        "или",
        "какой",
        "какие",
        "купить",
        "на",
        "не",
        "по",
        "под",
        "пожалуйста",
        "р",
        "руб",
        "рублей",
        "рубля",
        "с",
        "сколько",
        "стоит",
        "что",
        "это",
    }
)
MAX_TOKENS = 6


@dataclass(frozen=True, slots=True)
class SearchQuery:
    """What a human phrase means for a catalogue filter."""

    tokens: tuple[str, ...]
    min_price: Decimal | None = None
    max_price: Decimal | None = None

    @property
    def empty(self) -> bool:
        return not self.tokens


def parse_search(value: str) -> SearchQuery:
    """Split a phrase into words and an optional `до`/`от` price range."""
    text = " ".join(value.split())
    minimum = maximum = None
    for match in PRICE.finditer(text):
        if match.group("max_value") is not None:
            maximum = _money(match.group("max_value"))
        else:
            minimum = _money(match.group("min_value"))
    cleaned = PRICE.sub(" ", text).casefold().replace("ё", "е")
    words = re.findall(r"[a-zа-я0-9][a-zа-я0-9._-]*", cleaned)
    tokens = tuple(
        word for word in dict.fromkeys(words) if len(word) >= 2 and word not in STOP_WORDS
    )[:MAX_TOKENS]
    return SearchQuery(tokens, minimum, maximum)


def matches_tokens(text: str, tokens: tuple[str, ...]) -> bool:
    """Every token is in the text, case-folded; no token means no restriction."""
    if not tokens:
        return True
    haystack = text.casefold().replace("ё", "е")
    return all(token in haystack for token in tokens)


def _money(value: str) -> Decimal:
    return Decimal("".join(char for char in value if char.isdigit()) or "0")
