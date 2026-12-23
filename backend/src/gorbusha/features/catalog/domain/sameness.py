"""When two suppliers sell the same product: every characteristic agrees (owner, 2026-12-12).

A store compares offers only of the identical product: the same brand, model words, memory,
RAM and colour; the country is compared offer by offer. Names are written differently by
each supplier ("Apple iPhone 16 128GB Black (EAC)" and "iPhone 16 128Gb Black"), so the key
is built from the characteristics a name carries, not from the name itself: word order,
case, Russian colour names and certification marks do not matter, a different colour,
memory or model word always does.
"""

import re
from functools import lru_cache
from typing import Final

from gorbusha.features.catalog.domain.matching import identity
from gorbusha.features.catalog.domain.product_words import (
    COLOR_VOCABULARY,
    STRONG_QUALIFIERS,
    color_word,
)

# «12/256» без единиц — ОЗУ и память в гигабайтах.
BARE_PAIR: Final = re.compile(
    r"(?<![\d.])(\d{1,2})\s*[/+]\s*(\d{2,4})(?![\d.]|\s*(?:gb|tb|гб|тб))", re.I
)


def color_of(name: str, stated: str | None = None) -> str:
    """The product's colour in one spelling: the supplier's column first, else the name's."""
    for text in (stated or "", name):
        words = _words(text)
        found = sorted({color_word(word) for word in words} & COLOR_VOCABULARY)
        if found:
            return " ".join(found)
    return ""


# Рынок показывает одни и те же товары каждому магазину, а разбор имени стоит дороже чтения строки.
@lru_cache(maxsize=8_192)
def sameness_key(brand: str, name: str, storage: str | None, color: str | None) -> str:
    """The key two offers share only when they are the identical product."""
    facts = identity(BARE_PAIR.sub(r"\1/\2GB", name), brand)
    words = (facts.tokens | facts.qualifiers | facts.numbers) - COLOR_VOCABULARY
    # Повтор значим: «MacBook Pro 14 M5 Pro» — другой чип, а не та же модель.
    model = [*(words - STRONG_QUALIFIERS), *facts.strong]
    memory = (storage or facts.storage or "").replace(" ", "").lower()
    parts = (
        (facts.brand or brand).strip().casefold(),
        " ".join(sorted(model)),
        memory,
        facts.ram or "",
        color_of(name, color),
    )
    return "|".join(parts)


def _words(text: str) -> set[str]:
    cleaned = "".join(char if char.isalnum() else " " for char in text.casefold())
    return set(cleaned.split())
