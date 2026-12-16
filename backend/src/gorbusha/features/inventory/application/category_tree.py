"""Pure helpers over a store's category tree: subtrees, totals and cycle checks."""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class CategoryNode:
    """One category of the tree with the number of products filed directly into it."""

    id: UUID
    name: str
    parent_id: UUID | None
    products: int = 0


def key_of(name: str) -> str:
    """The case-insensitive identity of a category name."""
    return name.strip().casefold()


def subtree_ids(nodes: tuple[CategoryNode, ...], root_id: UUID) -> frozenset[UUID]:
    """The root category and every category nested inside it."""
    found = {root_id}
    grew = True
    while grew:
        grew = False
        for node in nodes:
            if node.parent_id in found and node.id not in found:
                found.add(node.id)
                grew = True
    return frozenset(found)


def subtree_keys(nodes: tuple[CategoryNode, ...], root_name: str) -> frozenset[str]:
    """Case-insensitive names of a category and its descendants; an unknown name stays itself."""
    key = key_of(root_name)
    roots = [node for node in nodes if key_of(node.name) == key]
    if not roots:
        return frozenset({key})
    removed: set[UUID] = set()
    for root in roots:
        removed.update(subtree_ids(nodes, root.id))
    return frozenset({key, *(key_of(node.name) for node in nodes if node.id in removed)})


def would_cycle(nodes: tuple[CategoryNode, ...], moving_id: UUID, parent_id: UUID | None) -> bool:
    """Whether making `parent_id` the new parent of `moving_id` closes a loop."""
    if parent_id is None:
        return False
    by_id = {node.id: node for node in nodes}
    current = by_id.get(parent_id)
    seen: set[UUID] = set()
    while current is not None and current.id not in seen:
        if current.id == moving_id:
            return True
        seen.add(current.id)
        current = None if current.parent_id is None else by_id.get(current.parent_id)
    return False


def totals(nodes: tuple[CategoryNode, ...]) -> dict[UUID, int]:
    """Each category's product count with the counts of all its descendants."""
    by_parent: dict[UUID | None, list[CategoryNode]] = {}
    for node in nodes:
        by_parent.setdefault(node.parent_id, []).append(node)
    result: dict[UUID, int] = {}

    def count(node: CategoryNode, path: set[UUID]) -> int:
        if node.id in result:
            return result[node.id]
        total = node.products
        next_path = path | {node.id}
        for child in by_parent.get(node.id, ()):
            if child.id not in next_path:
                total += count(child, next_path)
        result[node.id] = total
        return total

    for node in nodes:
        count(node, set())
    return result
