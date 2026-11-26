"""Fuzzy identity of a product across vendors' price lists (G1.2).

Two files rarely write the same product the same way: `128Gb` and `128 GB`, `12+ 256Gb`
and `12/256GB`, `F/DS` and `F DS`, a missing brand, a typo, a different order of words.
The matcher normalises those spellings, extracts the attributes that must agree (storage,
memory, colour, network, model qualifiers) and only then scores the remaining words. A
score above the threshold joins an existing product; everything else becomes a new one, so
an uncertain pair is never merged silently.
"""

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

CONFIDENCE = Decimal("0.80")
MARGIN = 0.035
WHITESPACE = re.compile(r"\s+")
TOKEN = re.compile(r"[a-z0-9]+(?:[./+-][a-z0-9]+)*")
STORAGE = re.compile(r"\b(\d{1,4})\s*(gb|tb|гб|тб)\b", re.IGNORECASE)
RAM_STORAGE = re.compile(r"\b(\d{1,2})\s*(?:\+|/)\s*(\d{2,4})\s*(gb|tb|гб|тб)\b", re.IGNORECASE)
COLORS: Final = frozenset(
    {
        "black",
        "white",
        "blue",
        "pink",
        "teal",
        "natural",
        "desert",
        "gold",
        "silver",
        "gray",
        "grey",
        "graphite",
        "purple",
        "green",
        "red",
        "orange",
        "yellow",
        "lavender",
        "sage",
        "midnight",
        "starlight",
        "ultramarine",
        "glacier",
        "burgundy",
        "mint",
        "titanium",
        "indigo",
        "denim",
        "coral",
        "bronze",
        "walnut",
        "obsidian",
        "moonstone",
        "fog",
        "fresh blue",
        "fresh mint",
        "pitch black",
        "light blue",
        "dark ash",
        "meteor silver",
        "arctic grey",
        "luna grey",
        "luna gray",
        "graphite matte",
        "shiny black",
        "brown havana",
        "star white",
        "night sky",
        "cloud",
        "cream",
        "rose",
        "violet",
        "beige",
        "cyan",
    }
)
STRONG_QUALIFIERS: Final = frozenset(
    {
        "pro",
        "max",
        "plus",
        "mini",
        "air",
        "anc",
        "ultra",
        "se",
        "fe",
        "lite",
        "neo",
        "fold",
        "flip",
        "duo",
    }
)
QUALIFIERS: Final = frozenset(
    {
        "pro",
        "max",
        "plus",
        "mini",
        "air",
        "anc",
        "ultra",
        "se",
        "fe",
        "lite",
        "neo",
        "fold",
        "flip",
        "duo",
        "5g",
        "4g",
        "wifi",
        "cellular",
        "inch",
    }
)
BRAND_WORDS: Final = frozenset(
    {
        "apple",
        "samsung",
        "xiaomi",
        "google",
        "honor",
        "oneplus",
        "hp",
        "lenovo",
        "meta",
        "whoop",
        "poco",
        "redmi",
    }
)
GENERIC: Final = frozenset({"with", "and", "the", "for", "gb", "tb", "new", "edition"})
BRAND_HINTS: Final = (
    (
        "Apple",
        ("iphone", "ipad", "macbook", "mac mini", "mac pro", "airpods", "apple watch", "apple"),
    ),
    ("Samsung", ("samsung", "galaxy")),
    ("Xiaomi", ("xiaomi", "poco", "redmi")),
    ("Google", ("google", "pixel")),
    ("Honor", ("honor",)),
    ("OnePlus", ("oneplus",)),
    ("HP", ("hp ", "omen", "omnibook", "spectre", "envy")),
    ("Lenovo", ("lenovo", "ideapad", "legion", "thinkpad", "idea tab")),
    ("Meta", ("meta", "oculus", "wayfarer", "skyler")),
    ("Whoop", ("whoop",)),
)


def brand_of(name: str) -> str | None:
    """The brand a name implies, for files whose sheet name is not a brand."""
    lower = name.casefold()
    return next(
        (brand for brand, hints in BRAND_HINTS if any(hint in lower for hint in hints)), None
    )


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
    numbers: frozenset[str]


@dataclass(frozen=True, slots=True)
class Match:
    """How well two names agree; `method` is `exact`, `fuzzy` or `sku`."""

    score: float
    method: str
    confidence: Decimal


def normalize(text: str) -> str:
    """Lowercase, unify Cyrillic storage units, punctuation and whitespace."""
    value = unicodedata.normalize("NFKC", text).casefold().replace("ё", "е")
    value = value.replace("гб", "gb").replace("тб", "tb")
    value = re.sub(r"wi[\s-]?fi", "wifi", value)
    value = re.sub(r"f[\s/.]*ds", "f ds", value)
    value = re.sub(r"\b(\d{1,2})\s*[+/]\s*(\d{2,4})\s*(gb|tb)\b", r"\1+\2\3", value)
    value = value.replace("×", "x").replace("–", " ").replace("—", " ").replace("-", " ")
    value = re.sub(r"[^a-z0-9а-я+./-]+", " ", value)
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


def _without_storage_and_ram(
    tokens: frozenset[str], storage: str | None, ram: str | None
) -> frozenset[str]:
    """Drop the storage size and RAM tokens the attributes already carry."""
    if storage:
        size = storage.split()[0]
        tokens = frozenset(
            token for token in tokens if not (size in token and ("gb" in token or "tb" in token))
        )
    if ram:
        tokens = frozenset(token for token in tokens if not token.startswith(f"{ram}+"))
    return tokens


def _numbers(tokens: frozenset[str], storage: str | None, ram: str | None) -> frozenset[str]:
    """The digits that are neither the storage size nor the RAM."""
    excluded = {storage.split()[0] if storage else "", ram or ""}
    return frozenset(token for token in tokens if token.isdigit() and token not in excluded)


def _brand(name: str, brand: str | None) -> str | None:
    """The brand given by the sheet or implied by the name."""
    return (brand or "").strip().casefold() or brand_of(name) or None


def identity(name: str, brand: str | None = None) -> Identity:
    """The normal form of a name, with the attributes that guard a match."""
    normalized = normalize(name)
    storage, ram = _storage_and_ram(normalized)
    found = frozenset(TOKEN.findall(normalized))
    qualifiers = found & QUALIFIERS
    tokens = _without_storage_and_ram(found, storage, ram)
    numbers = _numbers(tokens, storage, ram)
    words = tokens - BRAND_WORDS - GENERIC - qualifiers - numbers
    return Identity(
        normalized=normalized,
        tokens=frozenset(word for word in words if word),
        brand=_brand(name, brand),
        storage=storage,
        ram=ram,
        colors=frozenset(color for color in COLORS if color in normalized),
        qualifiers=qualifiers,
        numbers=numbers,
    )


def _levenshtein(left: str, right: str) -> int:
    """Edit distance, two rows at a time."""
    if left == right:
        return 0
    if len(left) < len(right):
        left, right = right, left
    previous = list(range(len(right) + 1))
    for index, char in enumerate(left, 1):
        current = [index]
        for column, other in enumerate(right, 1):
            current.append(
                min(
                    current[-1] + 1,
                    previous[column] + 1,
                    previous[column - 1] + (char != other),
                )
            )
        previous = current
    return previous[-1]


def _ratio(left: str, right: str) -> float:
    size = max(len(left), len(right))
    return 1.0 if size == 0 else 1.0 - _levenshtein(left, right) / size


def _token_score(left: frozenset[str], right: frozenset[str]) -> float:
    """Best one-to-one word similarity, tolerant of a typo or a missing brand word."""
    if not left and not right:
        return 1.0
    if not left or not right:
        return 0.0
    if left <= right or right <= left:
        return 1.0
    total = 0.0
    for word in left:
        total += max(
            (1.0 - _levenshtein(word, other) / max(len(word), len(other)) for other in right),
            default=0.0,
        )
    return total / max(len(left), len(right))


def _conflict(left: Identity, right: Identity) -> bool:
    """A pair that differs in a characteristic is not the same product, however close the words."""
    return any(
        (
            (left.storage is None) != (right.storage is None)
            or (
                left.storage is not None
                and right.storage is not None
                and left.storage != right.storage
            ),
            left.ram is not None and right.ram is not None and left.ram != right.ram,
            bool(left.colors) and bool(right.colors) and not (left.colors & right.colors),
            bool((left.qualifiers ^ right.qualifiers) & STRONG_QUALIFIERS),
            bool(left.qualifiers & {"5g", "4g"})
            and bool(right.qualifiers & {"5g", "4g"})
            and (left.qualifiers & {"5g", "4g"}) != (right.qualifiers & {"5g", "4g"}),
            bool(left.numbers) and bool(right.numbers) and left.numbers != right.numbers,
            bool(left.brand) and bool(right.brand) and left.brand != right.brand,
        )
    )


def compare(left: Identity, right: Identity) -> Match | None:
    """The match of two identities, or None when a characteristic disagrees."""
    if _conflict(left, right):
        return None
    if left.normalized == right.normalized:
        return Match(1.0, "exact", Decimal("1"))
    words = _token_score(left.tokens, right.tokens)
    letters = _ratio(left.normalized, right.normalized)
    contains = (
        1.0 if left.normalized in right.normalized or right.normalized in left.normalized else 0.0
    )
    score = 0.65 * words + 0.25 * letters + 0.10 * contains
    if score < float(CONFIDENCE):
        return None
    return Match(round(score, 4), "fuzzy", Decimal(str(round(score, 4))))
