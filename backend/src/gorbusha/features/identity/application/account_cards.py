"""The accounts a person belongs to, for `GET /v1/me` (G0.4).

The profile is the person's; the account list names each account they may enter with the
job title there. The read runs in the person's own tenancy scope, so row-level security
admits exactly their memberships.
"""

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import Principal
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountBrief


class AccountCards:
    """Reads the person's accounts with their status and job title."""

    def __init__(self, transactions: HomeTransactions, ports: PortDirectory) -> None:
        self._transactions = transactions
        self._ports = ports

    async def of(self, principal: Principal) -> tuple[AccountBrief, ...]:
        """The person's active memberships, oldest first."""
        async with self._transactions.begin(
            TenancyScope(principal.home, principal.user_id), read_only=True
        ) as session:
            found = await self._ports.get(ACCOUNT_READER).accounts_of(session, [principal.user_id])
        return found.get(principal.user_id, ())
