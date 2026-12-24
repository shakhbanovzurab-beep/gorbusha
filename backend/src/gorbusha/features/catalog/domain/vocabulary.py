"""Finding the terms of a multilingual vocabulary in a normalized text, by index.

A price list has thousands of names and the vocabulary hundreds of terms, so the terms are
looked up by the words of the text instead of being tried one after another.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from gorbusha.features.catalog.domain.matching import normalize

# Арабский, деванагари, хангыль, кана и иероглифы: слово ищется внутри строки, потому что
# пробелов между словами нет или к слову приклеен артикль.
_UNSPACED: Final = re.compile(r"[\u0600-\u06ff\u0900-\u097f\u1100-\u11ff\u2e80-\uffef]")
_SHORTEST_STEM: Final = 2


@dataclass(frozen=True, slots=True)
class _Term:
    """One term: its words, each whole or, with True, a stem any ending may follow."""

    label: str
    words: tuple[tuple[str, bool], ...]

    def length_at(self, tokens: list[str], start: int) -> int:
        """How many tokens the term takes from this place; 0 when it is not there."""
        if start + len(self.words) > len(tokens):
            return 0
        for (word, stem), token in zip(self.words, tokens[start:], strict=False):
            if not (token.startswith(word) if stem else token == word):
                return 0
        return len(self.words)


class Vocabulary:
    """Terms by label, written as `one|two words|stem*`."""

    def __init__(self, terms: Mapping[str, str]) -> None:
        self._whole: dict[str, list[_Term]] = {}
        self._stems: dict[str, list[_Term]] = {}
        self._pieces: list[tuple[str, str]] = []
        for label, line in terms.items():
            for text in line.split("|"):
                self._add(label, text)
        self._pieces.sort(key=lambda piece: -len(piece[0]))

    def _add(self, label: str, text: str) -> None:
        if _UNSPACED.search(text):
            self._pieces.append((normalize(text), label))
            return
        words = tuple(
            (word, raw.endswith("*"))
            for raw in text.split(" ")
            for word in normalize(raw.rstrip("*")).split()
        )
        first, stem = words[0]
        (self._stems if stem else self._whole).setdefault(first, []).append(_Term(label, words))

    def read(self, text: str) -> tuple[tuple[str, ...], str]:
        """The labels found in the text, in its order, and the text left without their terms.

        The longest term wins where several start: "memory card" is not a "card".
        """
        labels: dict[str, None] = {}
        if _UNSPACED.search(text):
            for piece, label in self._pieces:
                if piece in text:
                    labels.setdefault(label)
                    text = text.replace(piece, " ")
        tokens = text.split()
        rest: list[str] = []
        place = 0
        while place < len(tokens):
            term, taken = self._longest(tokens, place)
            if term is None:
                rest.append(tokens[place])
                place += 1
            else:
                labels.setdefault(term.label)
                place += taken
        return tuple(labels), " ".join(rest)

    def _longest(self, tokens: list[str], place: int) -> tuple[_Term | None, int]:
        token = tokens[place]
        candidates = list(self._whole.get(token, ()))
        for size in range(_SHORTEST_STEM, len(token) + 1):
            candidates += self._stems.get(token[:size], ())
        best: _Term | None = None
        taken = 0
        for term in candidates:
            length = term.length_at(tokens, place)
            if length > taken:
                best, taken = term, length
        return best, taken
