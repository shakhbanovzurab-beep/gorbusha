"""How many people hold a plan, as the catalogue asks before it removes one."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Final, Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class PlanHolding:
    """Who holds a plan: subscribers now, and every subscription record naming it."""

    current: int
    referenced: int


NOBODY: Final = PlanHolding(0, 0)


class PlanSubscribers(Protocol):
    """How many hold each plan."""

    async def counts(self, plan_ids: Collection[UUID]) -> Mapping[UUID, PlanHolding]:
        """The holding per plan; a plan nobody holds may be absent."""
        ...
