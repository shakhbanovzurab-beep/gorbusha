"""The identity of a good for the store's showcase: its characteristics and its country.

The sameness key (ADR 0097) compares everything but the country, which the market compares
offer by offer. A showcase position has one country, so here it joins the key. A supplier's
country is a column; a store often writes it into the name, by a flag or a word.
"""

import hashlib
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Final

from gorbusha.features.catalog.domain.matching import identity, normalize
from gorbusha.features.catalog.domain.price_intake.regions import (
    COUNTRY_NAMES,
    FLAG,
    ISO_CODES,
    flag_code,
)
from gorbusha.features.catalog.domain.sameness import sameness_key

KEY_PREFIX: Final = "GB-"
KEY_DIGITS: Final = 12
# Границы слова: «Oman» внутри «Romance» — не страна.
COUNTRY_WORD: Final = re.compile(
    r"(?<!\w)("
    + "|".join(re.escape(name) for name in sorted(COUNTRY_NAMES, key=len, reverse=True))
    + r")(?!\w)",
    re.IGNORECASE,
)
ENGLISH_CODES: Final = {"uk": "GB"}


@dataclass(frozen=True, slots=True)
class GoodName:
    """A name without its country, and the country it or the good's own field names."""

    text: str
    country: str


def country_of(text: str) -> str:
    """The ISO code a country field means: a flag, a code or a name; empty when unknown."""
    value = text.strip()
    if not value:
        return ""
    flag = flag_code(value)
    if flag is not None:
        return flag
    lowered = value.casefold()
    if lowered in ENGLISH_CODES:
        return ENGLISH_CODES[lowered]
    if value.upper() in ISO_CODES:
        return value.upper()
    found = COUNTRY_WORD.search(value)
    return "" if found is None else COUNTRY_NAMES[found.group(1).casefold()]


def read_name(name: str, country: str) -> GoodName:
    """Take the country out of the name; the good's own country field wins over it.

    Two-letter codes stay in the name: «SE» and «IT» are as often a model as a country.
    """
    stated = country_of(country)
    if not stated:
        flag = flag_code(name)
        word = COUNTRY_WORD.search(name)
        stated = flag or ("" if word is None else COUNTRY_NAMES[word.group(1).casefold()])
    text = COUNTRY_WORD.sub(" ", FLAG.sub(" ", name))
    return GoodName(" ".join(text.split()), stated)


# Весь рынок и товары магазина проходят здесь на каждом чтении, а разбор имени дорог.
@lru_cache(maxsize=32_768)
def good_keys(
    brand: str, name: str, memory: str, color: str, country: str
) -> tuple[str, str, str] | None:
    """The model key, the key with the country and the country's code of a good."""
    read = read_name(name, country)
    text, storage = _with_memory(read.text, memory)
    sameness = sameness_key(brand, text, storage, color or None)
    maker, model, *_ = sameness.split("|")
    if not maker or not model:
        return None
    return _digest(sameness), _digest(f"{sameness}|{read.country}"), read.country


def _with_memory(name: str, memory: str) -> tuple[str, str | None]:
    """The name and the storage to compare by: a name without memory takes the field's.

    A store writes the field its own way — with a unit in its language, as "12/256" or as a bare
    "256" — so it is read like a name; a bare number means gigabytes.
    """
    value = normalize(memory)
    if value.isdigit():
        value = f"{value}gb"
    if value and identity(name).storage is None:
        return f"{name} {value}", None
    return name, identity(value).storage


def _digest(text: str) -> str:
    return KEY_PREFIX + hashlib.sha256(text.encode()).hexdigest()[:KEY_DIGITS].upper()
