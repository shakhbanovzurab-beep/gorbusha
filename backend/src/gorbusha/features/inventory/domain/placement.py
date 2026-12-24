"""Which of the store's own categories a supplier's good belongs to (ADR 0128).

The store's tree is walked from the top. Every category on the way is a set of demands read
from its name; a good goes down while nothing contradicts it and ends in the category that
says the most about it. The order of the levels does not matter: "Apple → iPhone" and
"Phones → Apple" are read alike. A category is never created and never guessed: where the tree
gives no answer or two equal ones, the good stays without a category and says why.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Final, Protocol
from uuid import UUID

from gorbusha.features.catalog.contracts.traits import GoodTraits, category_traits

type Facts = frozenset[tuple[str, str]]


class TreeNode(Protocol):
    """One category of the store's tree."""

    @property
    def id(self) -> UUID: ...
    @property
    def name(self) -> str: ...
    @property
    def parent_id(self) -> UUID | None: ...


class Doubt(StrEnum):
    """Why a good has no category."""

    NOTHING = "nothing"
    SEVERAL = "several"


class Origin(StrEnum):
    """Who chose the category."""

    TREE = "tree"
    MODEL = "model"
    RULE = "rule"


@dataclass(frozen=True, slots=True)
class Placement:
    """The category a good got, or the reason it got none."""

    category_id: UUID | None = None
    name: str = ""
    doubt: Doubt | None = None
    origin: Origin = Origin.TREE
    # Точнее может ответить только тот, кто понял названия, которых не прочитал разбор.
    unread: bool = False
    # Какое правило магазина сработало: о модели или обо всём типе и бренде.
    rule: str | None = None


# Складной корпус — линейка, а не вариант модели вроде «Pro».
_FORMS: Final = frozenset({"fold", "flip"})
NOWHERE: Final = Placement(doubt=Doubt.NOTHING)


class _Fit(StrEnum):
    MEETS = "meets"
    # Обёртка вроде «Каталог»: ничего не требует и сама товаров не берёт.
    WRAPS = "wraps"
    UNREAD = "unread"
    REFUTES = "refutes"


@dataclass(frozen=True, slots=True)
class _Category:
    id: UUID
    name: str
    labels: tuple[GoodTraits, ...]
    ancestors: tuple[UUID, ...]
    children: tuple[_Category, ...]
    # Рядом есть «Pro» или «Max»: категория без них — только базовая модель.
    base_only: bool = False


@dataclass(slots=True)
class _Walk:
    """What one walk over the tree has found."""

    met: list[tuple[Facts, _Category]] = field(default_factory=list)
    unread: list[_Category] = field(default_factory=list)


class Shelves:
    """The store's categories, read once and asked about every good."""

    def __init__(self, nodes: Sequence[TreeNode], vocabulary: frozenset[str]) -> None:
        self._vocabulary = vocabulary
        self._nodes = {node.id: node for node in nodes}
        self._roots = _tree(nodes)
        self._known: dict[GoodTraits, Placement] = {}

    def named(self, category_id: UUID | None) -> str | None:
        """The name of a category that is still in the tree."""
        node = self._nodes.get(category_id) if category_id is not None else None
        return None if node is None else node.name

    def place(self, good: GoodTraits) -> Placement:
        """The most exact category that nothing about the good contradicts."""
        found = self._known.get(good)
        if found is None:
            found = self._known[good] = self._placed(good)
        return found

    def place_all(self, goods: Iterable[GoodTraits]) -> None:
        """Place many goods ahead of the questions about each."""
        for good in goods:
            self.place(good)

    def refutes(self, good: GoodTraits, category_id: UUID) -> bool:
        """Whether the category or one above it contradicts the good."""
        level, refuted = self._roots, False
        while level:
            step = next(
                (item for item in level if item.id == category_id or _contains(item, category_id)),
                None,
            )
            if step is None:
                return True
            refuted = refuted or self._fit(step, good)[0] is _Fit.REFUTES
            if step.id == category_id:
                return refuted
            level = step.children
        return True

    def _placed(self, good: GoodTraits) -> Placement:
        walk = _Walk()
        for root in self._roots:
            self._visit(root, good, frozenset(), walk)
        if not walk.met:
            return Placement(doubt=Doubt.NOTHING, unread=bool(walk.unread))
        most = max(len(facts) for facts, _ in walk.met)
        best = [category for facts, category in walk.met if len(facts) == most]
        deepest = max(best, key=lambda item: len(item.ancestors))
        if any(item.id not in (deepest.id, *deepest.ancestors) for item in best):
            return Placement(doubt=Doubt.SEVERAL, unread=True)
        inside = any(deepest.id in item.ancestors for item in walk.unread)
        spare = any(label.other for label in deepest.labels) and bool(walk.unread)
        return Placement(deepest.id, deepest.name, unread=inside or spare)

    def _visit(self, category: _Category, good: GoodTraits, above: Facts, walk: _Walk) -> None:
        fit, facts = self._fit(category, good)
        if fit is _Fit.REFUTES:
            return
        if fit is _Fit.UNREAD:
            # Под непрочитанным («Уценка», «Новинки») молча не раскладываем и вложенное.
            walk.unread.append(category)
            return
        whole = above | facts
        if fit is _Fit.MEETS:
            walk.met.append((whole, category))
        for child in category.children:
            self._visit(child, good, whole, walk)

    def _fit(self, category: _Category, good: GoodTraits) -> tuple[_Fit, Facts]:
        """The best answer among the alternatives the category's name joins."""
        answers = [self._answer(label, good, category) for label in category.labels]
        for wanted in (_Fit.MEETS, _Fit.WRAPS, _Fit.UNREAD):
            facts = [found for fit, found in answers if fit is wanted]
            if facts:
                return wanted, max(facts, key=len)
        return _Fit.REFUTES, frozenset()

    def _answer(
        self, label: GoodTraits, good: GoodTraits, category: _Category
    ) -> tuple[_Fit, Facts]:
        if label.other:
            return _Fit.MEETS, frozenset()
        if _contradicts(label, good, base_only=category.base_only):
            return _Fit.REFUTES, frozenset()
        missing = [word for word in label.words if not _says(good, word)]
        if any(word in self._vocabulary for word in missing):
            return _Fit.REFUTES, frozenset()
        facts = _facts(label)
        if missing or _unstated(label, good) or (not facts and label.named):
            return _Fit.UNREAD, frozenset()
        return (_Fit.MEETS, facts) if facts else (_Fit.WRAPS, facts)


def _contradicts(label: GoodTraits, good: GoodTraits, *, base_only: bool) -> bool:
    """Whether the good states something else than the category demands."""
    stated = (
        (label.storage, good.storage),
        (label.country, good.country),
        (label.target, good.target),
        (label.brand, "" if label.brand in good.words else good.brand),
    )
    if any(wanted and has and wanted != has for wanted, has in stated):
        return True
    if label.types and good.types and not label.types & good.types:
        return True
    if not label.numbers <= good.numbers:
        return True
    return _another_variant(label, good, base_only=base_only)


def _another_variant(label: GoodTraits, good: GoodTraits, *, base_only: bool) -> bool:
    """Whether the category is for another variant of the model: "Pro", "Ultra", "FE"."""
    if label.strong - _FORMS:
        return label.strong != good.strong
    # «Galaxy Z Fold» берёт и «Z Fold Ultra», пока для него нет своей категории.
    if label.strong and label.strong != good.strong & _FORMS:
        return True
    return base_only and bool(good.strong - _FORMS)


def _unstated(label: GoodTraits, good: GoodTraits) -> bool:
    """Whether the category demands something the good says nothing about."""
    return (
        bool(label.types and not good.types)
        or bool(label.target and not good.target)
        or bool(label.storage and not good.storage)
        or bool(label.country and not good.country)
    )


def _says(good: GoodTraits, word: str) -> bool:
    """Whether the good's name has the word; a series letter meets its numbers: S — S26."""
    if word in good.words:
        return True
    return len(word) == 1 and any(
        item.startswith(word) and item[1:2].isdigit() for item in good.words
    )


def _facts(label: GoodTraits) -> Facts:
    """What the category states, one by one: more of them is a more exact category."""
    return frozenset(
        (
            *(("type", item) for item in label.wider),
            *(("word", item) for item in label.words),
            *(("number", item) for item in label.numbers),
            *(("strong", item) for item in label.strong),
            *(
                (kind, value)
                for kind, value in (
                    ("target", label.target),
                    ("storage", label.storage),
                    ("country", label.country),
                )
                if value
            ),
        )
    )


def _tree(nodes: Sequence[TreeNode]) -> tuple[_Category, ...]:
    """The categories with what their names say, from the top; a broken chain is a root."""
    ids = {node.id for node in nodes}
    children: dict[UUID | None, list[TreeNode]] = {}
    for node in sorted(nodes, key=lambda item: (item.name.casefold(), str(item.id))):
        parent = node.parent_id if node.parent_id in ids else None
        children.setdefault(parent, []).append(node)
    labels = {node.id: category_traits(node.name) for node in nodes}

    def grown(node: TreeNode, ancestors: tuple[UUID, ...]) -> _Category:
        below = (*ancestors, node.id)
        return _Category(
            node.id,
            node.name,
            labels[node.id],
            ancestors,
            tuple(grown(child, below) for child in children.get(node.id, ())),
            _has_variants(node, nodes, labels),
        )

    return tuple(grown(node, ()) for node in children.get(None, ()))


def _has_variants(
    node: TreeNode, nodes: Iterable[TreeNode], labels: Mapping[UUID, tuple[GoodTraits, ...]]
) -> bool:
    """Whether the tree keeps this line's "Pro" or "Max" in a category that is not inside."""
    own = labels[node.id]
    if not any(label.numbers and label.strong <= _FORMS for label in own):
        return False
    lines = {(label.words, label.strong & _FORMS) for label in own}
    return any(
        node.id not in {other.id, other.parent_id}
        and any(
            label.strong - _FORMS and (label.words, label.strong & _FORMS) in lines
            for label in labels[other.id]
        )
        for other in nodes
    )


def _contains(category: _Category, category_id: UUID) -> bool:
    return any(
        child.id == category_id or _contains(child, category_id) for child in category.children
    )
