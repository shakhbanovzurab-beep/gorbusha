"""Which store account a bound inventory tool acts for."""

from uuid import UUID

from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountKind


async def store_org(
    transactions: Transactions, ports: PortDirectory, context: ToolContext
) -> UUID | None:
    """The thread account when it is a store; None for another side or no account."""
    org = context.scope.org_id
    if org is None:
        return None
    async with transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        facts = await ports.get(ACCOUNT_READER).account(session, org)
    return org if facts is not None and facts.kind is AccountKind.STORE else None
