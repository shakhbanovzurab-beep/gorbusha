"""When two suppliers sell the same product: every characteristic agrees (owner, 2026-12-12).

A store compares offers only of the identical product: the same brand, model words, memory,
RAM and colour; the country is compared offer by offer. Names are written differently by
each supplier («Apple iPhone 16 128GB Черный (EAC)» and «iPhone 16 128Gb Black»), so the key
is built from the characteristics a name carries, not from the name itself: word order,
case, Russian colour names and certification marks do not matter, a different colour,
memory or model word always does.
"""

import re
from typing import Final

from gorbusha.features.catalog.domain.matching import COLORS, identity

# Русские цвета — к английским, как их пишет большинство прайсов; синонимы — к одному.
COLOR_WORDS: Final = {
    "черный": "black", "чёрный": "black", "белый": "white", "синий": "blue", "голубой": "blue",
    "розовый": "pink", "золотой": "gold", "золотистый": "gold", "серебристый": "silver",
    "серебряный": "silver", "серый": "gray", "grey": "gray", "графитовый": "graphite",
    "фиолетовый": "purple", "лавандовый": "lavender", "зеленый": "green", "зелёный": "green",
    "красный": "red", "оранжевый": "orange", "желтый": "yellow", "жёлтый": "yellow",
    "бежевый": "beige", "коричневый": "brown", "бирюзовый": "teal", "мятный": "mint",
    "титановый": "titanium", "натуральный": "natural", "пустынный": "desert",
}  # fmt: skip
# «12/256» без единиц — ОЗУ и память в гигабайтах.
BARE_PAIR: Final = re.compile(
    r"(?<![\d.])(\d{1,2})\s*[/+]\s*(\d{2,4})(?![\d.]|\s*(?:gb|tb|гб|тб))", re.I
)
# Знаки сертификации и рынка, а не свойства товара.
NOISE: Final = frozenset({"eac", "рст", "ростест", "ru", "global", "version", "new", "новый"})


def color_of(name: str, stated: str | None = None) -> str:
    """The product's colour in one spelling: the supplier's column first, else the name's."""
    for text in (stated or "", name):
        words = _words(text)
        found = sorted({COLOR_WORDS.get(word, word) for word in words} & _COLOR_SET)
        if found:
            return " ".join(found)
    return ""


def sameness_key(brand: str, name: str, storage: str | None, color: str | None) -> str:
    """The key two offers share only when they are the identical product."""
    facts = identity(BARE_PAIR.sub(r"\1/\2GB", name), brand)
    model = {
        word
        for word in (*facts.tokens, *facts.qualifiers, *facts.numbers)
        if word not in NOISE and COLOR_WORDS.get(word, word) not in _COLOR_SET
    }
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


# Слова-уточнения цвета: «Deep Blue» и «Sky Blue» — не «Blue».
SHADES: Final = frozenset(
    {"deep", "sky", "space", "light", "dark", "jet", "rose", "cosmic", "mist", "titanium",
     "natural", "desert", "cloud", "ice", "icy", "mint", "beige", "brown"}
)  # fmt: skip
_COLOR_SET: Final = frozenset(COLORS) | frozenset(COLOR_WORDS.values()) | SHADES
