"""The supplier's products, found by what a row's name says instead of one by one.

A price list of six thousand rows against as many products is thirty-six million pairs. The
products are indexed by their characteristics, and by their words with each one left out, so
a row is compared only with the products that agree on everything but a misspelt word.
"""

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Final
from uuid import UUID

from gorbusha.features.catalog.domain.matching import Identity, Match, same_product
from gorbusha.features.catalog.domain.product_words import LINE_WORDS

# Два товара, различимые лишь тем, чего строка не назвала, ближе этого — выбирать нельзя.
MARGIN: Final = 0.035

type _Key = tuple[str | None, tuple[str, ...], frozenset[str], frozenset[str]]


@dataclass(slots=True)
class KnownProducts:
    """The products a row may join; one added later is found by the next row."""

    _whole: dict[_Key, list[tuple[UUID, Identity]]] = field(
        default_factory=lambda: defaultdict(list)
    )
    _without_one: dict[_Key, list[tuple[UUID, Identity]]] = field(
        default_factory=lambda: defaultdict(list)
    )

    def add(self, product_id: UUID, facts: Identity) -> None:
        """Make a product findable."""
        words = facts.tokens - LINE_WORDS
        self._whole[_key(facts, words)].append((product_id, facts))
        for word in words:
            self._without_one[_key(facts, words - {word})].append((product_id, facts))

    def find(self, wanted: Identity) -> tuple[UUID, Match] | None:
        """The one product this name means; None when there is none or two fit alike."""
        best: tuple[UUID, Match] | None = None
        second = 0.0
        for product_id, facts in self._candidates(wanted):
            match = same_product(wanted, facts)
            if match is None or (best is not None and product_id == best[0]):
                continue
            if best is None or match.score > best[1].score:
                second = 0.0 if best is None else best[1].score
                best = (product_id, match)
            else:
                second = max(second, match.score)
        if best is None or (best[1].score < 1.0 and best[1].score - second < MARGIN):
            return None
        return best

    def _candidates(self, wanted: Identity) -> Iterator[tuple[UUID, Identity]]:
        """The products with the same words, or else with all of them but one."""
        words = wanted.tokens - LINE_WORDS
        same = self._whole.get(_key(wanted, words), ())
        if same:
            yield from same
            return
        for word in words:
            yield from self._without_one.get(_key(wanted, words - {word}), ())


def _key(facts: Identity, words: frozenset[str]) -> _Key:
    return facts.storage, facts.strong, facts.numbers, words
