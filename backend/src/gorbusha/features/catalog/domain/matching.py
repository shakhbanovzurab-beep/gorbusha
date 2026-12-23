"""Whether two names from vendors' price lists mean one product (G1.2, ADR 0097).

Two files rarely write the same product the same way: `128Gb` and `128 GB`, `12+ 256Gb`
and `12/256GB`, `F/DS` and `F DS`, a missing brand, a typo, a different order of words.
`identity` normalises those spellings and splits a name into characteristics. Two questions
are asked of a pair, and they differ in how sure the answer must be:

- `same_product` joins a price list's row to a catalogue product without asking anybody, so
  every characteristic has to agree. A word only one name has — `17e` against `17`, `Pro`,
  `Nano-texture`, a colour — is a different product with a different price.
- `compare` scores how close two names are, for a list of candidates somebody chooses from.
"""

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from typing import Final

from gorbusha.features.catalog.domain.product_words import (
    BRAND_WORDS,
    COLOR_VOCABULARY,
    COLORS,
    GENERIC,
    LINE_WORDS,
    NETWORKS,
    QUALIFIERS,
    STRONG_QUALIFIERS,
    brand_of,
    color_word,
)

CONFIDENCE = Decimal("0.80")
TYPO_PENALTY: Final = 0.05
UNKNOWN_PENALTY: Final = 0.1
# Без пометки планшет обычно с Wi-Fi; остальные сети — отдельный товар с другой ценой.
IMPLIED_NETWORK: Final = "wifi"
WHITESPACE = re.compile(r"\s+")
TOKEN = re.compile(r"[^\W_]+(?:[./+-][^\W_]+)*")
SPACED_MEMORY = re.compile(r"\b(\d{1,4})\s+(gb|tb)\b")
MEMORY = re.compile(r"\d{1,4}(?:gb|tb)?")
STORAGE = re.compile(r"\b(\d{1,4})\s*(gb|tb)\b")
RAM_STORAGE = re.compile(r"\b(\d{1,2})\+(\d{1,4})(gb|tb)\b")
# Опечаткой считается одна правка на пять букв: в коротком слове буква меняет смысл.
LETTERS_PER_TYPO: Final = 5


@dataclass(frozen=True, slots=True)
class Identity:
    """The words and attributes of one product name."""

    normalized: str
    tokens: frozenset[str]
    brand: str | None
    storage: str | None
    ram: str | None
    colors: frozenset[str]
    qualifiers: frozenset[str]
    # С повторами: «MacBook Pro M5 Pro» и «MacBook Pro M5» — разные чипы.
    strong: tuple[str, ...]
    numbers: frozenset[str]


@dataclass(frozen=True, slots=True)
class Match:
    """How well two names agree; `method` is `exact` or `fuzzy`."""

    score: float
    method: str
    confidence: Decimal


def normalize(text: str) -> str:
    """Lowercase, unify Cyrillic storage units, punctuation and whitespace."""
    value = unicodedata.normalize("NFKC", text).casefold().replace("ё", "е")
    value = value.replace("гб", "gb").replace("тб", "tb")
    value = re.sub(r"wi[\s-]?fi", "wifi", value)
    value = re.sub(r"f[\s/.]*ds", "f ds", value)
    value = re.sub(r"\b(\d{1,2})\s*[+/]\s*(\d{1,4})\s*(gb|tb)\b", r"\1+\2\3", value)
    value = value.replace("×", "x").replace("–", " ").replace("—", " ").replace("-", " ")
    value = re.sub(r"[^\w+./-]+|_+", " ", value)
    return WHITESPACE.sub(" ", value).strip(" .-/+")


def _storage_and_ram(name: str) -> tuple[str | None, str | None]:
    pair = RAM_STORAGE.search(name)
    if pair is not None:
        return f"{int(pair.group(2))} {pair.group(3).upper()}", str(int(pair.group(1)))
    found = STORAGE.findall(name)
    if not found:
        return None, None
    values = [(int(number), unit.upper()) for number, unit in found]
    storage = f"{values[-1][0]} {values[-1][1]}"
    ram = str(values[0][0]) if len(values) > 1 else None
    return storage, ram


def _words(normalized: str) -> list[str]:
    """The name's words in order, repeats kept, without the memory the attributes carry."""
    words: list[str] = []
    for token in TOKEN.findall(SPACED_MEMORY.sub(r"\1\2", normalized)):
        parts = re.split(r"[/+]", token)
        if any(part.endswith(("gb", "tb")) and MEMORY.fullmatch(part) for part in parts):
            words.extend(part for part in parts if not MEMORY.fullmatch(part))
        else:
            words.append(token)
    return [color_word(word) for word in words]


def _brand(name: str, brand: str | None) -> str | None:
    """The brand given by the sheet or implied by the name."""
    return (brand or "").strip().casefold() or brand_of(name) or None


def identity(name: str, brand: str | None = None) -> Identity:
    """The normal form of a name, with the attributes that guard a match."""
    normalized = normalize(name)
    storage, ram = _storage_and_ram(normalized)
    words = _words(normalized)
    found = frozenset(words)
    known_brand = _brand(name, brand)
    numbers = frozenset(word for word in found if word.isdigit())
    qualifiers = found & QUALIFIERS
    said = BRAND_WORDS | frozenset(normalize(known_brand or "").split()) | GENERIC
    return Identity(
        normalized=normalized,
        tokens=found - said - qualifiers - numbers,
        brand=None if known_brand is None else known_brand.casefold(),
        storage=storage,
        ram=ram,
        colors=found & COLORS,
        qualifiers=qualifiers,
        strong=tuple(sorted(word for word in words if word in STRONG_QUALIFIERS)),
        numbers=numbers,
    )


def edit_distance(left: str, right: str) -> int:
    """Levenshtein's distance; one column of the table is one integer (Myers, 1999)."""
    if len(left) > len(right):
        left, right = right, left
    if not left:
        return len(right)
    places: dict[str, int] = {}
    for index, char in enumerate(left):
        places[char] = places.get(char, 0) | (1 << index)
    full, last = (1 << len(left)) - 1, 1 << (len(left) - 1)
    up, down, distance = full, 0, len(left)
    for char in right:
        equal = places.get(char, 0)
        vertical = equal | down
        horizontal = (((equal & up) + up) ^ up) | equal
        rise, fall = down | (full & ~(horizontal | up)), up & horizontal
        distance += bool(rise & last) - bool(fall & last)
        rise = ((rise << 1) | 1) & full
        up = ((fall << 1) & full) | (full & ~(vertical | rise))
        down = rise & vertical
    return distance


@lru_cache(maxsize=65_536)
def is_typo(left: str, right: str) -> bool:
    """Whether two different words are one word misspelt.

    A word with a digit is a model or a size, and two words of the vocabulary are two values
    of a characteristic: neither is ever a typo of the other.
    """
    allowed = max(len(left), len(right)) // LETTERS_PER_TYPO
    if abs(len(left) - len(right)) > allowed or not (left.isalpha() and right.isalpha()):
        return False
    known = COLOR_VOCABULARY | QUALIFIERS
    if left in known and right in known:
        return False
    return edit_distance(left, right) <= allowed


def disagrees(left: Identity, right: Identity) -> bool:
    """A pair that differs in a characteristic is not one product, however close the words."""
    networks = left.qualifiers & NETWORKS, right.qualifiers & NETWORKS
    return any(
        (
            left.storage != right.storage,
            bool(left.ram) and bool(right.ram) and left.ram != right.ram,
            bool(left.colors) and bool(right.colors) and not (left.colors & right.colors),
            left.strong != right.strong,
            all(networks) and networks[0] != networks[1],
            bool(left.numbers) and bool(right.numbers) and left.numbers != right.numbers,
            bool(left.brand) and bool(right.brand) and left.brand != right.brand,
        )
    )


def same_product(left: Identity, right: Identity) -> Match | None:
    """The match of one product written twice, or None when any characteristic is in doubt.

    One misspelt word is forgiven, and so is RAM or `Wi-Fi` that only one name states; each
    lowers the score, so of two products that differ in it neither is chosen.
    """
    if left.normalized == right.normalized and not disagrees(left, right):
        return Match(1.0, "exact", Decimal(1))
    networks = (left.qualifiers ^ right.qualifiers) & NETWORKS
    if disagrees(left, right) or left.numbers != right.numbers or networks - {IMPLIED_NETWORK}:
        return None
    extra = left.tokens - right.tokens - LINE_WORDS
    missing = right.tokens - left.tokens - LINE_WORDS
    if len(extra) != len(missing) or len(extra) > 1:
        return None
    if extra and not is_typo(next(iter(extra)), next(iter(missing))):
        return None
    unknown = (left.ram != right.ram) + bool(networks)
    score = round(1.0 - TYPO_PENALTY * len(extra) - UNKNOWN_PENALTY * unknown, 4)
    return Match(score, "fuzzy", Decimal(str(score)))


def _ratio(left: str, right: str) -> float:
    size = max(len(left), len(right))
    return 1.0 if size == 0 else 1.0 - edit_distance(left, right) / size


def _token_score(left: frozenset[str], right: frozenset[str]) -> float:
    """Best word similarity, tolerant of a typo or a word only one name has."""
    if left <= right or right <= left:
        return 1.0 if bool(left) == bool(right) else 0.0
    total = sum(max(_ratio(word, other) for other in right) for word in left)
    return total / max(len(left), len(right))


def compare(left: Identity, right: Identity) -> Match | None:
    """How close two names are, or None when a characteristic disagrees or they are far."""
    if disagrees(left, right):
        return None
    if left.normalized == right.normalized:
        return Match(1.0, "exact", Decimal(1))
    words = _token_score(left.tokens, right.tokens)
    letters = _ratio(left.normalized, right.normalized)
    contains = left.normalized in right.normalized or right.normalized in left.normalized
    score = round(0.65 * words + 0.25 * letters + 0.10 * contains, 4)
    if score < CONFIDENCE:
        return None
    return Match(score, "fuzzy", Decimal(str(score)))
