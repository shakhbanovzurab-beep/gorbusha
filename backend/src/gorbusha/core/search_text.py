"""Text normalization, tokenization and spelling variants shared by platform search."""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from typing import Final

from gorbusha.core.search_lexicon import ALIAS_FORMS, ALIASES, SYNONYM_GROUPS

MAX_TERMS: Final = 8
MAX_VARIANTS: Final = 40
_WORD: Final = re.compile(r"[^\W_]+", re.UNICODE)
_BOUNDARY: Final = re.compile(r"(?<=\d)(?=[^\W\d_])|(?<=[^\W\d_])(?=\d)")
_CYRILLIC: Final = re.compile(r"[а-я]")
_LATIN: Final = re.compile(r"[a-z]")
_RUSSIAN_ENDINGS: Final = (
    "ами",
    "ями",
    "ого",
    "его",
    "ому",
    "ему",
    "ыми",
    "ими",
    "ую",
    "юю",
    "ых",
    "их",
    "ий",
    "ый",
    "ой",
    "ая",
    "ое",
    "ые",
    "ие",
    "ов",
    "ев",
    "ей",
    "ам",
    "ям",
    "ах",
    "ях",
    "ом",
    "ем",
    "а",
    "я",
    "ы",
    "и",
    "у",
    "ю",
    "е",
    "о",
)
_SYNONYMS: Final = {word: group for group in SYNONYM_GROUPS for word in group}
_CYR_TO_LAT: Final = {
    "а": "a",
    "б": "b",
    "в": "v",
    "г": "g",
    "д": "d",
    "е": "e",
    "ё": "e",
    "ж": "zh",
    "з": "z",
    "и": "i",
    "й": "i",
    "к": "k",
    "л": "l",
    "м": "m",
    "н": "n",
    "о": "o",
    "п": "p",
    "р": "r",
    "с": "s",
    "т": "t",
    "у": "u",
    "ф": "f",
    "х": "h",
    "ц": "ts",
    "ч": "ch",
    "ш": "sh",
    "щ": "shch",
    "ъ": "",
    "ы": "y",
    "ь": "",
    "э": "e",
    "ю": "yu",
    "я": "ya",
}
_LAT_DIGRAPHS: Final = {
    "ph": "ф",
    "sh": "ш",
    "ch": "ч",
    "th": "т",
    "zh": "ж",
    "kh": "х",
    "ck": "к",
    "qu": "кв",
}
_LAT_TO_CYR: Final = {
    "a": "а",
    "b": "б",
    "c": "к",
    "d": "д",
    "e": "е",
    "f": "ф",
    "g": "г",
    "h": "х",
    "i": "и",
    "j": "дж",
    "k": "к",
    "l": "л",
    "m": "м",
    "n": "н",
    "o": "о",
    "p": "п",
    "q": "к",
    "r": "р",
    "s": "с",
    "t": "т",
    "u": "у",
    "v": "в",
    "w": "в",
    "x": "кс",
    "y": "и",
    "z": "з",
}
_VOWELS: Final = frozenset("aeiouy")


def normalize_text(value: str) -> str:
    """Case-folded NFKC text with the yo letter unified to its plain vowel."""
    return unicodedata.normalize("NFKC", value).casefold().replace("ё", "е")


def tokenize(value: str) -> tuple[str, ...]:
    """Search words: letters and digits, with a boundary between them."""
    found: list[str] = []
    for raw in _WORD.findall(normalize_text(value)):
        found.extend(part for part in _BOUNDARY.split(raw) if part)
    return tuple(found)


def canonical_word(word: str) -> str:
    """The canonical spelling of a word: a known alias becomes its Latin name."""
    return ALIASES.get(word, word)


@lru_cache(maxsize=4096)
def search_terms(value: str) -> tuple[str, ...]:
    """The normalized query words, aliases resolved and repeated words folded."""
    terms: list[str] = []
    for word in tokenize(value):
        mapped = canonical_word(word)
        if mapped not in terms:
            terms.append(mapped)
    if not terms:
        fallback = normalize_text(value).strip()
        if fallback:
            terms.append(fallback)
    return tuple(terms[:MAX_TERMS])


def escape_like(value: str) -> str:
    """Literal LIKE text: its wildcards and escape character stand for themselves."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _stems(word: str) -> list[str]:
    """Common Russian endings and English plural endings removed when a stem stays useful."""
    found: list[str] = []
    if _CYRILLIC.search(word):
        for ending in _RUSSIAN_ENDINGS:
            if word.endswith(ending) and len(word) - len(ending) >= 3:
                found.append(word[: -len(ending)])
                break
    elif _LATIN.search(word) and len(word) >= 4 and word.endswith("s"):
        if not word.endswith("ss"):
            found.append(word[:-1])
        if word.endswith("es") and len(word) >= 5:
            found.append(word[:-2])
    return found


def _cyr_to_lat(word: str) -> tuple[str, ...]:
    """Latin spellings of a Cyrillic word, including its initial vowel read as Latin i."""
    candidates = [word]
    if word.startswith("ай") and len(word) > 2:
        candidates.append("i" + word[2:])
    return tuple(
        value
        for candidate in candidates
        if (value := "".join(_CYR_TO_LAT.get(char, char) for char in candidate))
    )


def _lat_word(word: str) -> str:
    out: list[str] = []
    index = 0
    while index < len(word):
        pair = word[index : index + 2]
        if pair in _LAT_DIGRAPHS:
            out.append(_LAT_DIGRAPHS[pair])
            index += 2
            continue
        char = word[index]
        if char == "c":
            following = word[index + 1] if index + 1 < len(word) else ""
            out.append("с" if following in "eiy" else "к")
        else:
            out.append(_LAT_TO_CYR.get(char, char))
        index += 1
    return "".join(out)


def _lat_to_cyr(word: str) -> tuple[str, ...]:
    """Cyrillic spellings of a Latin word, with the initial i prefix and dropped final e."""
    base = _lat_word(word)
    variants = [base]
    if word.startswith("i") and len(word) > 1 and word[1] not in _VOWELS:
        prefixed = "ай" + _lat_word(word[1:])
        variants.append(prefixed)
        if prefixed.endswith("е") and len(prefixed) > 4:
            variants.append(prefixed[:-1])
    if base.endswith("е") and len(base) > 4:
        variants.append(base[:-1])
    return tuple(dict.fromkeys(variants))


def _add_variant(forms: list[str], value: str) -> None:
    if value and value not in forms and len(forms) < MAX_VARIANTS:
        forms.append(value)


def _seeds_of(raw: str, base: str) -> list[str]:
    seeds = [raw, base]
    for seed in (raw, base):
        for stem in _stems(seed):
            _add_variant(seeds, stem)
    return seeds


def _add_translations(forms: list[str], seeds: list[str]) -> None:
    for seed in seeds:
        if _CYRILLIC.search(seed):
            for variant in _cyr_to_lat(seed):
                _add_variant(forms, variant)
        elif _LATIN.search(seed):
            for variant in _lat_to_cyr(seed):
                _add_variant(forms, variant)


@lru_cache(maxsize=4096)
def search_variants(token: str) -> tuple[str, ...]:
    """All spellings of one word that may stand for the same thing in a text."""
    raw = normalize_text(token)
    base = canonical_word(raw)
    forms: list[str] = []
    _add_variant(forms, raw)
    _add_variant(forms, base)
    seeds = _seeds_of(raw, base)
    for seed in seeds:
        _add_variant(forms, seed)
    _add_translations(forms, seeds)
    for form in ALIAS_FORMS.get(base, ()):
        _add_variant(forms, form)
    group = _SYNONYMS.get(base) or _SYNONYMS.get(raw)
    if group is not None:
        for word in group:
            _add_variant(forms, word)
    return tuple(forms)


def _yo_forms(value: str) -> tuple[str, ...]:
    """Normalized form and its yo-written variant for SQL ILIKE on raw columns."""
    found = [value]
    if "е" in value:
        found.append(value.replace("е", "ё", 1))
        found.append(value.replace("е", "ё"))
    return tuple(dict.fromkeys(found))


@lru_cache(maxsize=4096)
def search_patterns(token: str) -> tuple[str, ...]:
    """Escaped LIKE patterns for the distinct spellings of one search word, yo included."""
    kept: list[str] = []
    for variant in sorted(search_variants(token), key=len):
        if variant and not any(part in variant for part in kept if len(part) >= 3):
            kept.append(variant)
    patterns: list[str] = []
    for variant in kept:
        for written in _yo_forms(variant):
            pattern = f"%{escape_like(written)}%"
            if pattern not in patterns:
                patterns.append(pattern)
    return tuple(patterns)
