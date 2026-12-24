"""The vocabulary of product names: colours, qualifiers, brands and words that say nothing.

Price lists come in Russian and in English, often mixed in one line, so a colour is read in
every spelling and gender of either language and compared in one. A word outside these lists
is never dropped: it is a characteristic of the product, whatever its alphabet.
"""

import re
from typing import Final

COLORS: Final = frozenset(
    {
        "black", "white", "blue", "pink", "teal", "natural", "desert", "gold", "silver", "gray",
        "graphite", "purple", "green", "red", "orange", "yellow", "lavender", "sage", "midnight",
        "starlight", "ultramarine", "glacier", "burgundy", "mint", "titanium", "indigo", "denim",
        "coral", "bronze", "walnut", "obsidian", "moonstone", "fog", "cloud", "cream", "rose",
        "violet", "beige", "cyan", "brown", "azure",
    }
)  # fmt: skip
# Русские цвета — к английским, как их пишет большинство прайсов; синонимы — к одному.
COLOR_WORDS: Final = {
    "черный": "black", "белый": "white", "синий": "blue", "голубой": "azure",
    "розовый": "pink", "золотой": "gold", "золотистый": "gold", "серебристый": "silver",
    "серебряный": "silver", "серый": "gray", "grey": "gray", "графитовый": "graphite",
    "фиолетовый": "purple", "лавандовый": "lavender", "зеленый": "green",
    "красный": "red", "оранжевый": "orange", "желтый": "yellow",
    "бежевый": "beige", "коричневый": "brown", "бирюзовый": "teal", "мятный": "mint",
    "титановый": "titanium", "натуральный": "natural", "пустынный": "desert",
}  # fmt: skip
# Слова-уточнения цвета: «Deep Blue» и «Sky Blue» — не «Blue».
SHADES: Final = frozenset(
    {"deep", "sky", "space", "light", "dark", "jet", "rose", "cosmic", "mist", "titanium",
     "natural", "desert", "cloud", "ice", "icy", "mint", "beige", "brown"}
)  # fmt: skip
COLOR_VOCABULARY: Final = COLORS | SHADES
# «Белая», «белое», «белые» — тот же цвет, что «белый»: сравнивается основа прилагательного.
_ENDINGS: Final = frozenset({"ый", "ий", "ой", "ая", "яя", "ое", "ее", "ые", "ие"})
_COLOR_STEMS: Final = {word[:-2]: color for word, color in COLOR_WORDS.items() if word != "grey"}

STRONG_QUALIFIERS: Final = frozenset(
    {
        "pro", "max", "plus", "mini", "air", "anc", "ultra", "se", "fe", "lite", "neo", "fold",
        "flip", "duo",
    }
)  # fmt: skip
NETWORKS: Final = frozenset({"4g", "5g", "wifi", "lte", "cellular"})
QUALIFIERS: Final = STRONG_QUALIFIERS | NETWORKS | {"inch"}
BRAND_WORDS: Final = frozenset(
    {
        "apple", "samsung", "xiaomi", "google", "honor", "oneplus", "hp", "lenovo", "meta",
        "whoop",
    }
)  # fmt: skip
# Линейка, которую поставщик опускает, когда её называет колонка бренда: «15 128GB Black».
LINE_WORDS: Final = frozenset({"iphone", "galaxy"})
# Знаки сертификации и рынка, а не свойства товара.
NOISE: Final = frozenset({"eac", "рст", "ростест", "ru", "global", "version", "new", "новый"})
GENERIC: Final = frozenset({"with", "and", "the", "for", "gb", "tb", "edition"}) | NOISE
_SHORT_HINT: Final = 6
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
    ("HP", ("hp", "omen", "omnibook", "spectre", "envy")),
    ("Lenovo", ("lenovo", "ideapad", "legion", "thinkpad", "idea tab")),
    ("Meta", ("meta", "oculus", "wayfarer", "skyler")),
    ("Whoop", ("whoop",)),
)


# «metal case» — не Meta: слово ищется с начала, а короткое — и до конца.
_BRANDS: Final = tuple(
    (
        brand,
        re.compile(
            "|".join(
                rf"(?<!\w){re.escape(hint)}{r'(?![^\W\d_])' if len(hint) <= _SHORT_HINT else ''}"
                for hint in hints
            )
        ),
    )
    for brand, hints in BRAND_HINTS
)


def brand_of(name: str) -> str | None:
    """The brand a name implies, for files whose sheet name is not a brand."""
    lower = name.casefold()
    return next((brand for brand, pattern in _BRANDS if pattern.search(lower)), None)


def color_word(word: str) -> str:
    """A colour's word in its one spelling; any other word unchanged."""
    plain = word.replace("ё", "е")
    if plain in COLOR_WORDS:
        return COLOR_WORDS[plain]
    if plain[-2:] in _ENDINGS:
        return _COLOR_STEMS.get(plain[:-2], word)
    return word
