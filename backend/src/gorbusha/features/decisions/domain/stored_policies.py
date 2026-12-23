"""The policy versions kept in the database, and the port that reads them."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

from gorbusha.features.decisions.domain.verdicts import Cut


@dataclass(frozen=True, slots=True)
class StoredPolicy:
    """A version in force as stored: its state, the revision it uses and that revision's cuts."""

    point: str
    version: int
    state: str
    revision: int
    digest: str
    cuts: Mapping[str, Cut]


class PoliciesUnreadableError(Exception):
    """The store could not be read: the database is down or the read failed."""


class StoredPolicies(Protocol):
    """Where the versions in force are kept."""

    async def in_force(self) -> Sequence[StoredPolicy]:
        """Every version in shadow or active; `PoliciesUnreadableError` when unreadable."""
        ...
