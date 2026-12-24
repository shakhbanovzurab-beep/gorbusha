"""The characteristics a product and a store's category are compared by.

A product's name and a category's name are read into the same shape, so a category is a set of
demands ("Apple", "phone", "18", "Pro") and a product either meets them or not. Colour and
certification marks are not among them; the memory and the country are, because stores make
categories of them too.
"""

import re
from dataclasses import dataclass, replace
from functools import lru_cache
from typing import Final

from gorbusha.features.catalog.domain.matching import identity, normalize
from gorbusha.features.catalog.domain.product_types import TypeReading, read_type, with_broader
from gorbusha.features.catalog.domain.product_words import (
    COLOR_VOCABULARY,
    GENERIC,
    NETWORKS,
    brand_of,
)
from gorbusha.features.catalog.domain.supply import read_name
from gorbusha.features.catalog.domain.type_words import EMPTY_WORDS, JOINING_WORDS, OTHER_WORDS
from gorbusha.features.catalog.domain.vocabulary import Vocabulary

_OTHER: Final = Vocabulary({"other": OTHER_WORDS})
_EMPTY: Final = Vocabulary({"empty": EMPTY_WORDS})
_JOINED: Final = re.compile(
    rf"\s*[,;/|&+]\s*|\s+(?:{'|'.join(map(re.escape, JOINING_WORDS.split('|')))})\s+", re.IGNORECASE
)
# «M5 Pro», «Core Ultra 7» — чип, а не вариант модели: «MacBook Pro M5 Max» остаётся «Pro».
_CHIP: Final = re.compile(r"\b(m\d{1,2}) (?:pro|max|ultra)\b|\bcore ultra\b|\bryzen ai max\b")

# «F/DS», «B/DS» — буква региона и две SIM-карты, а не серия «Galaxy F».
_SIM_CARDS: Final = re.compile(r"\b[a-z]{1,2}/ds\b", re.IGNORECASE)
_IMPLIED_LINES: Final = {"apple": "iphone", "samsung": "galaxy"}


@dataclass(frozen=True, slots=True)
class GoodTraits:
    """What a name says; an empty field is one it does not state."""

    # Тип товара; у товара вместе с более широкими типами.
    types: frozenset[str] = frozenset()
    # Для чего аксессуар: тип устройства.
    target: str = ""
    brand: str = ""
    words: frozenset[str] = frozenset()
    numbers: frozenset[str] = frozenset()
    strong: frozenset[str] = frozenset()
    storage: str = ""
    country: str = ""
    # «Прочее»: принимает то, чему нет точного места.
    other: bool = False
    # В названии осталось слово, а не одна обёртка вроде «Каталог».
    named: bool = True

    @property
    def wider(self) -> frozenset[str]:
        """The types with every broader one they belong to."""
        return frozenset(item for kind in self.types for item in with_broader(kind))

    @property
    def model(self) -> str:
        """The key all variants of one model share: no memory, colour or country."""
        kind = _narrow(self.types)
        words = " ".join(sorted(self.words))
        return "|".join(
            (kind, words, " ".join(sorted(self.numbers)), " ".join(sorted(self.strong)))
        )

    @property
    def line(self) -> str:
        """The key of everything of one type and brand."""
        return f"{_narrow(self.types)}|{self.brand}"


@lru_cache(maxsize=16_384)
def product_traits(
    name: str, brand: str = "", country: str = "", groups: tuple[str, ...] = ()
) -> GoodTraits:
    """What a supplier's product is; its supplier's groups give the type its name does not."""
    name = _SIM_CARDS.sub(" ", name)
    read = _read(name, brand)
    kind, target = _settled(_typed(name, brand), groups, brand)
    if not kind and read.brand == "apple" and read.numbers and read.storage:
        kind = "phone"
    words = read.words
    if kind == "phone" and read.brand in _IMPLIED_LINES:
        # Прайс с колонкой бренда пишет «15 128GB Black»: линейка подразумевается.
        words |= {_IMPLIED_LINES[read.brand]}
    return replace(read, types=with_broader(kind), target=target, words=words, country=country)


def _typed(name: str, brand: str) -> TypeReading:
    """The type of a name; the brand kept in its own column helps to know the model line."""
    found = read_type(name)
    if found.sure or not brand or brand_of(name):
        return found
    # «A36 128Gb» — телефон только потому, что он Samsung.
    whole = read_type(f"{brand} {name}")
    return whole if whole.sure else found


def _settled(reading: TypeReading, groups: tuple[str, ...], brand: str) -> tuple[str, str]:
    """The product's type and target, checked against the groups its supplier keeps it in.

    A model line or the first words of a name are certain. A word from the middle of a long
    description ("… 512Gb SSD", "metal case") is not: there the supplier's own group knows better.
    """
    if reading.sure:
        return reading.kind, reading.target
    for group in reversed(groups):
        found = read_type(group)
        if found.kind and found.kind not in with_broader(reading.kind):
            return found.kind, found.target
        if found.kind:
            return reading.kind, reading.target
    # Группа говорит о другом, а слова «Home» в названии мало, чтобы назвать товар домашним.
    if any(_speaks(group, brand) for group in groups) or reading.kind == "home":
        return "", ""
    return reading.kind, reading.target


def _speaks(group: str, brand: str) -> bool:
    """Whether a group's name says more than a brand, a number or a bare "Price"."""
    if brand_of(group):
        return False
    left = set(_EMPTY.read(normalize(group))[1].split()) - set(normalize(brand).split())
    return any(word.isalpha() and len(word) > 1 for word in left)


@lru_cache(maxsize=8_192)
def category_traits(name: str) -> tuple[GoodTraits, ...]:
    """What a category's name demands: one reading per alternative it joins."""
    found_other, left = _OTHER.read(normalize(name))
    if found_other and not _EMPTY.read(left)[1]:
        return (GoodTraits(other=True),)
    stated = read_name(name, "")
    parts = [part for part in _JOINED.split(stated.text) if part.strip()]
    readings: list[GoodTraits] = []
    for part in parts or [name]:
        found = replace(_read(part, ""), country=stated.country)
        readings.append(_continued(found, readings[0]) if readings else found)
    return tuple(readings)


def _continued(found: GoodTraits, first: GoodTraits) -> GoodTraits:
    """The second half of "iPhone 18 Pro / Pro Max": what it leaves out, the first one said."""
    if found.types or found.words:
        return found
    return replace(
        found,
        types=first.types,
        brand=first.brand,
        words=first.words,
        numbers=found.numbers or first.numbers,
        named=first.named or found.named,
    )


def _read(name: str, brand: str) -> GoodTraits:
    reading = read_type(name)
    rest = _CHIP.sub(r"\1", reading.rest)
    facts = identity(rest, brand)
    maker = normalize(brand)
    named = (brand_of(name) or brand_of(brand) or "").casefold()
    makers = {maker, named} - {""}
    said = {word for item in makers for word in item.split()}
    left = " ".join(facts.tokens - COLOR_VOCABULARY - GENERIC)
    words = frozenset(_EMPTY.read(left)[1].split()) | said
    return GoodTraits(
        types=frozenset({reading.kind}) - {""},
        target=reading.target,
        brand=named or maker,
        words=words,
        numbers=facts.numbers,
        strong=facts.qualifiers - NETWORKS - {"inch"},
        storage=(facts.storage or "").replace(" ", "").lower(),
        named=bool(_EMPTY.read(normalize(name))[1]),
    )


def _narrow(types: frozenset[str]) -> str:
    """The most exact of a product's types."""
    return next((kind for kind in sorted(types) if with_broader(kind) == types), "")
