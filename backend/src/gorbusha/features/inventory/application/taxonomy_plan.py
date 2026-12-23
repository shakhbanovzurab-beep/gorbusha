"""Pure taxonomy validation and rule matching (no database, no model)."""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from gorbusha.features.inventory.domain.products import AssortmentItem

MAX_NAME = 120
MAX_KEYWORD = 120
MAX_DEPTH = 10
# Ответ целиком живёт в журнале эффектов, до 8 КБ: у каждого списка в нём своя доля.
UNMATCHED_BYTES = 3_000
OVERLAP_BYTES = 2_000
FILED_BYTES = 1_500
OVERLAP_EXAMPLES = 3

type Path = tuple[str, ...]


@dataclass(frozen=True, slots=True)
class PathIssue:
    """Why a set of paths cannot form one unique-name tree with one parent per name."""

    kind: str
    name: str
    path: Path
    parent: tuple[str, ...] = ()
    other_parent: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ExistingIssue:
    """Why a path disagrees with the existing category tree."""

    name: str
    path: Path
    parent: str | None
    expected: str | None


@dataclass(frozen=True, slots=True)
class PathCheck:
    """The unique valid paths and every path-shape problem found in a plan."""

    paths: tuple[Path, ...]
    issues: tuple[PathIssue, ...]


@dataclass(frozen=True, slots=True)
class Overlap:
    """Goods this plan moves into one category while a rule of another one fits them too."""

    filed: str
    also_fits: str
    goods: int
    examples: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class TaxonomyMatch:
    """The frozen assignments, declared paths, already-filed and unmatched goods of one plan."""

    paths: tuple[Path, ...]
    entries: tuple[dict[str, str | None], ...]
    already_assigned: int
    unmatched_count: int
    unmatched_text: str
    # Сколько товаров окажется в конечных категориях, считая уже разложенные; крупные первыми.
    filed: Mapping[str, int]
    overlaps: tuple[Overlap, ...]

    @property
    def total(self) -> int:
        return len(self.entries) + self.already_assigned + self.unmatched_count

    @property
    def assigned_total(self) -> int:
        """Goods filed into a valid leaf after this plan runs."""
        return len(self.entries) + self.already_assigned


def clean_path(raw: Sequence[object]) -> Path | None:
    """A path of 1..MAX_DEPTH non-empty trimmed names within the category limit."""
    if not 1 <= len(raw) <= MAX_DEPTH:
        return None
    names = [str(part).strip() for part in raw]
    if any(not name or len(name) > MAX_NAME for name in names):
        return None
    return tuple(names)


def validate_paths(paths: Sequence[Path]) -> PathCheck:
    """The unique valid paths and all repeated/other-parent problems among them."""
    unique: list[Path] = []
    seen_paths: set[tuple[str, ...]] = set()
    parents: dict[str, tuple[str, ...]] = {}
    issues: list[PathIssue] = []
    seen_issues: set[tuple[object, ...]] = set()
    for path in paths:
        broken = False
        folded = tuple(part.casefold() for part in path)
        for index, name in enumerate(path):
            key = folded[index]
            if key in folded[:index]:
                signature: tuple[object, ...] = ("repeated", key, folded)
                if signature not in seen_issues:
                    seen_issues.add(signature)
                    issues.append(PathIssue("repeated", name, path, path[:index]))
                broken = True
                break
            parent = path[:index]
            previous = parents.get(key)
            previous_folded = () if previous is None else tuple(p.casefold() for p in previous)
            if previous is not None and previous_folded != folded[:index]:
                signature = ("different_parent", key, previous_folded, folded[:index])
                if signature not in seen_issues:
                    seen_issues.add(signature)
                    issues.append(PathIssue("different_parent", name, path, parent, previous))
                broken = True
            elif previous is None:
                parents[key] = parent
        if not broken and folded not in seen_paths:
            seen_paths.add(folded)
            unique.append(path)
    return PathCheck(tuple(unique), tuple(issues))


def validate_existing(
    paths: Sequence[Path], existing: Mapping[str, str | None]
) -> tuple[ExistingIssue, ...]:
    """Every path whose category name already sits under another parent."""
    issues: list[ExistingIssue] = []
    seen: set[tuple[str, str | None, str | None]] = set()
    for path in paths:
        parent: str | None = None
        for name in path:
            key = name.casefold()
            if key in existing:
                actual = existing[key]
                expected = None if parent is None else parent.casefold()
                actual_key = None if actual is None else actual.casefold()
                signature = (key, actual_key, expected)
                if actual_key != expected and signature not in seen:
                    seen.add(signature)
                    issues.append(ExistingIssue(name, path, actual, parent))
            parent = name
    return tuple(issues)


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
) -> tuple[Path, ...]:
    """The good's category first, then the other ones whose rules fit it as well."""
    chosen = overrides.get(item.sku.strip().casefold())
    if chosen is not None:
        return (chosen,)
    haystack = f"{item.sku} {item.name}".casefold()
    found: dict[str, Path] = {}
    for path, words in rules:
        if any(word in haystack for word in words):
            found.setdefault(path[-1].casefold(), path)
    return tuple(found.values())


def _overlaps(moved: Sequence[tuple[AssortmentItem, tuple[Path, ...]]]) -> tuple[Overlap, ...]:
    """The pairs of categories that claim the same goods, the largest first."""
    pairs: dict[tuple[str, str], list[str]] = {}
    for item, paths in moved:
        for other in paths[1:]:
            pairs.setdefault((paths[0][-1], other[-1]), []).append(f"{item.sku} {item.name}"[:60])
    largest = sorted(pairs.items(), key=lambda pair: -len(pair[1]))
    found = [
        Overlap(filed, other, len(names), tuple(names[:OVERLAP_EXAMPLES]))
        for (filed, other), names in largest
    ]
    return tuple(within(found, OVERLAP_BYTES))


def match_rules(
    goods: Sequence[AssortmentItem],
    rules: Sequence[tuple[Path, Sequence[str]]],
    overrides: Mapping[str, Path],
    *,
    filed_leaves: frozenset[str] = frozenset(),
) -> TaxonomyMatch:
    """Match goods by override or rule; goods already in a valid leaf stay filed."""
    cleaned_rules = _clean_rules(rules)
    entries: list[dict[str, str | None]] = []
    unmatched: list[str] = []
    moved: list[tuple[AssortmentItem, tuple[Path, ...]]] = []
    filed: Counter[str] = Counter()
    already = 0
    for item in goods:
        paths = _choose(item, cleaned_rules, overrides)
        if not paths:
            if item.category.strip().casefold() in filed_leaves:
                already += 1
                filed[item.category.strip()] += 1
            else:
                unmatched.append(f"{item.sku}\t{item.name}")
            continue
        chosen = paths[0]
        filed[chosen[-1]] += 1
        if item.category.strip().casefold() != chosen[-1].casefold():
            moved.append((item, paths))
        entries.append(
            {
                "row": None if item.id is None else str(item.id),
                "product_id": None if item.product_id is None else str(item.product_id),
                "supply": None if item.supply is None else item.supply.sku,
                "category": chosen[-1],
            }
        )
    return TaxonomyMatch(
        paths=tuple(dict.fromkeys((*[path for path, _ in cleaned_rules], *overrides.values()))),
        entries=tuple(entries),
        already_assigned=already,
        unmatched_count=len(unmatched),
        unmatched_text="\n".join(within(unmatched, UNMATCHED_BYTES)),
        filed=dict(within(filed.most_common(), FILED_BYTES)),
        overlaps=_overlaps(moved),
    )


def within[T](items: Iterable[T], limit: int) -> list[T]:
    """The first items whose text takes no more than `limit` bytes."""
    kept: list[T] = []
    used = 0
    for item in items:
        used += len(str(item).encode()) + 1
        if used > limit:
            break
        kept.append(item)
    return kept
