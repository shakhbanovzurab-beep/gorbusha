"""The account's side of the market, as Leo's analytics tools read it."""

from uuid import UUID

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountKind


async def account_kind(
    transactions: Transactions, ports: PortDirectory, org: UUID
) -> AccountKind | None:
    """The account's kind, or None when the account does not exist."""
    async with transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        facts = await ports.get(ACCOUNT_READER).account(session, org)
    return None if facts is None else facts.kind
