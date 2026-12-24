"""Where every supplier's good stands in the store's category tree (ADR 0128).

Nothing here is stored per good: the answer is computed from the current tree and the current
market, so a renamed category, a moved branch or a new price list needs no refiling. What is
stored is what cannot be computed: the store's rules and the model's answers.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import Final
from uuid import UUID

from gorbusha.features.catalog.contracts.traits import GoodTraits
from gorbusha.features.inventory.domain.placement import NOWHERE, Origin, Placement, Shelves


def model_rule(good: GoodTraits) -> str:
    """The key of a rule about one model in all its memories, colours and countries."""
    return f"model:{good.model}"


def line_rule(good: GoodTraits) -> str | None:
    """The key of a rule about every good of one type and brand; None when either is unknown."""
    return f"line:{good.line}" if good.types and good.brand else None


@dataclass(frozen=True, slots=True)
class Filing:
    """The store's tree, the goods of the market and what was decided about them."""

    shelves: Shelves
    goods: Mapping[str, GoodTraits] = field(default_factory=dict)
    # Правило магазина → категория; None — такие товары магазин держит без категории.
    rules: Mapping[str, UUID | None] = field(default_factory=dict)
    # Модель → категория, которую выбрала нейросеть; None — подходящей в дереве нет.
    verdicts: Mapping[str, UUID | None] = field(default_factory=dict)

    def place(self, key: str) -> Placement:
        """The good's category: the store's rule, then the tree, then the model's answer."""
        good = self.goods.get(key)
        if good is None:
            return NOWHERE
        for rule in (model_rule(good), line_rule(good)):
            if rule is not None and rule in self.rules:
                chosen = self.rules[rule]
                name = self.shelves.named(chosen) or ""
                return Placement(chosen, name, origin=Origin.RULE, rule=rule)
        found = self.shelves.place(good)
        if not found.unread:
            return found
        answer = self.verdicts.get(good.model)
        answered = self.shelves.named(answer)
        if answer is None or answered is None or self.shelves.refutes(good, answer):
            return found
        return Placement(answer, answered, origin=Origin.MODEL)

    def doubtful(self, key: str) -> bool:
        """Whether only reading the names' meaning can settle the good's place."""
        good = self.goods.get(key)
        if good is None:
            return False
        return replace(self, verdicts={}).place(key).unread


NO_FILING: Final = Filing(Shelves((), frozenset()))
