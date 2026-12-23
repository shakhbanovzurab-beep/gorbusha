"""Whether an answer is written in the language it was due in, told by its script or its words.

Names of goods and companies stay Latin in every language, so a script counts once it carries a
fair part of the letters; languages that share the Latin script are told by their own small
words. Only the evaluation reads this: no logic of the product depends on a language.
"""

import re
import unicodedata
from collections import Counter
from typing import Final

SCRIPTS: Final = {
    "ru": ("CYRILLIC",), "ar": ("ARABIC",), "ko": ("HANGUL",), "hi": ("DEVANAGARI",),
    "zh-Hant": ("CJK",), "ja": ("HIRAGANA", "KATAKANA", "CJK"),
}  # fmt: skip
# Слова, общие для нескольких языков, стоят у каждого из них и потому никого не выделяют.
WORDS: Final = {
    "en": "the of and is in for to are your with was no have not we do i from which how on last",
    "fr": "le la les de des en et du une pour vous dans sur aucun pas est au que qui avec ce sont",
    "de": "der die das und ist für sie den von mit keine sind im ein wie viele auf noch in welche",
    "nl": "de het een van en is voor je met er geen zijn op uw in welke hoeveel nog wat dagen",
    "it": "il di e che la per è non dei nel sono con gli una le in quale ultimi giorni ho da",
    "es": "el los de y es en para las del la no con una por su qué que cuánto últimos días mis",
    "pt-BR": "o os de e é em para das do dos não com uma por no a que qual são últimos dias",
    "tr": "ve bir bu için son ile olarak yok var en gün toplam da kaç hangi ne adet günde",
    "vi": "của là và có trong không cho ngày được các với một bán hàng nào tôi còn",
    "id": "dan yang di untuk dengan tidak dari ini anda ada hari dalam adalah pada berapa saya",
}
# Доля букв своей письменности: названия товаров остаются латиницей.
SCRIPT_SHARE: Final = 0.25
LATIN_SHARE: Final = 0.7
WORD: Final = re.compile(r"[^\W\d_]+")
FEWEST_WORDS: Final = 4


def written_in(text: str, code: str) -> bool:
    """Whether the text reads as the language; too short a text is given the benefit."""
    words = WORD.findall(text.casefold())
    if len(words) < FEWEST_WORDS:
        return True
    if code in SCRIPTS:
        return _script_share(text, SCRIPTS[code]) >= SCRIPT_SHARE
    if _script_share(text, ("LATIN",)) < LATIN_SHARE:
        return False
    counted = Counter(words)
    scores = {
        language: sum(counted[word] for word in known.split()) for language, known in WORDS.items()
    }
    best = max(scores.values())
    return best == 0 or scores[code] == best


def _script_share(text: str, scripts: tuple[str, ...]) -> float:
    letters = [sign for sign in text if sign.isalpha()]
    own = sum(unicodedata.name(sign, "").startswith(scripts) for sign in letters)
    return own / len(letters) if letters else 1.0
