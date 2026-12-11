"""How many accounts the platform holds, for the platform operator's Leo (agent plan AG-D5).

Counts only, never a person: the accounts by state, and those registered in the last days,
read in a platform transaction, as the admin's search reads them.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final, Protocol

from gorbusha.core.ports.keys import PortKey


@dataclass(frozen=True, slots=True)
class AccountTotals:
    """The accounts by state, and how many registered in the period."""

    by_state: Mapping[str, int]
    registered: int


class AccountCounts(Protocol):
    """Counts the platform's accounts."""

    async def counts(self, days: int) -> AccountTotals:
        """The accounts by state, and those registered in the last `days` days."""
        ...


ACCOUNT_COUNTS: Final = PortKey[AccountCounts]("identity.account_counts")
