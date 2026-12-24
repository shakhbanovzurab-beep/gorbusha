"""How a supplier groups its own goods: the path of one product in the supplier's tree.

The groups are kept as the supplier wrote them. They never become a store's categories; they
hint at what a product is when its name does not say (ADR 0128).
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

MAX_NAME: Final = 200
MAX_DEPTH: Final = 12


class GroupSource(StrEnum):
    """Where the group comes from: ids of different sources never meet."""

    FILE = "file"
    ONE_C = "1c"


@dataclass(frozen=True, slots=True)
class SupplierGroup:
    """One group of a supplier, named by the id its source gives it."""

    source: GroupSource
    external_id: str
    # Названия от верхней группы до самой группы.
    path: tuple[str, ...]


def group_of_column(category: str | None) -> SupplierGroup | None:
    """The group a price list's category column or sheet names; its name is its id."""
    name = " ".join((category or "").split())[:MAX_NAME]
    return SupplierGroup(GroupSource.FILE, name.casefold(), (name,)) if name else None
