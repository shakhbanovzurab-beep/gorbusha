"""Pure taxonomy validation and rule matching (no database, no model)."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from gorbusha.features.inventory.domain.products import AssortmentItem

MAX_NAME = 120
MAX_KEYWORD = 120
MAX_UNMATCHED_TEXT = 4_000

type Path = tuple[str, str, str]


@dataclass(frozen=True, slots=True)
class TaxonomyMatch:
    """The frozen assignments, declared paths and unmatched goods of one plan."""

    paths: tuple[Path, ...]
    entries: tuple[dict[str, str | None], ...]
    unmatched_count: int
    unmatched_text: str

    @property
    def total(self) -> int:
        return len(self.entries) + self.unmatched_count


def clean_path(raw: Sequence[object]) -> Path | None:
    """A path of exactly three non-empty trimmed names within the category limit."""
    if len(raw) != 3:
        return None
    names = [str(part).strip() for part in raw]
    if any(not name or len(name) > MAX_NAME for name in names):
        return None
    if len({name.casefold() for name in names}) != 3:
        return None
    return names[0], names[1], names[2]


def validate_paths(paths: Sequence[Path]) -> tuple[Path, ...] | None:
    """The unique paths when each category name has one parent in the tree."""
    unique: list[Path] = []
    parents: dict[str, tuple[str, ...]] = {}
    for path in paths:
        for index, name in enumerate(path):
            key = name.casefold()
            parent = tuple(part.casefold() for part in path[:index])
            previous = parents.get(key)
            if previous is not None and previous != parent:
                return None
            parents[key] = parent
        if path not in unique:
            unique.append(path)
    return tuple(unique)


def _clean_rules(
    rules: Sequence[tuple[Path, Sequence[str]]],
) -> list[tuple[Path, tuple[str, ...]]]:
    cleaned: list[tuple[Path, tuple[str, ...]]] = []
    for path, keywords in rules:
        words = tuple(word.strip().casefold() for word in keywords if word.strip())
        if not words or any(len(word) > MAX_KEYWORD for word in words):
            raise ValueError
        cleaned.append((path, words))
    return cleaned


def _choose(
    item: AssortmentItem,
    rules: Sequence[tuple[Path, tuple[str, ...]]],
    overrides: Mapping[str, Path],
) -> Path | None:
    chosen = overrides.get(item.sku.strip().casefold())
    if chosen is not None:
        return chosen
    haystack = f"{item.sku} {item.name}".casefold()
    return next((path for path, words in rules if any(word in haystack for word in words)), None)


def match_rules(
    goods: Sequence[AssortmentItem],
    rules: Sequence[tuple[Path, Sequence[str]]],
    overrides: Mapping[str, Path],
) -> TaxonomyMatch:
    """Match each good by exact SKU override first, then the first rule with a keyword hit."""
    cleaned_rules = _clean_rules(rules)
    entries: list[dict[str, str | None]] = []
    unmatched: list[tuple[str, str]] = []
    for item in goods:
        chosen = _choose(item, cleaned_rules, overrides)
        if chosen is None:
            unmatched.append((item.sku, item.name))
            continue
        entries.append(
            {
                "row": None if item.id is None else str(item.id),
                "product_id": None if item.product_id is None else str(item.product_id),
                "category": chosen[2],
            }
        )
    return TaxonomyMatch(
        paths=tuple(dict.fromkeys((*[path for path, _ in cleaned_rules], *overrides.values()))),
        entries=tuple(entries),
        unmatched_count=len(unmatched),
        unmatched_text=_unmatched_text(unmatched),
    )


def _unmatched_text(items: Iterable[tuple[str, str]]) -> str:
    lines: list[str] = []
    used = 0
    for sku, name in items:
        line = f"{sku}\t{name}"
        if used + len(line.encode()) + 1 > MAX_UNMATCHED_TEXT:
            break
        lines.append(line)
        used += len(line.encode()) + 1
    return "\n".join(lines)
