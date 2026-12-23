"""What the catalogue's tools share: strict arguments and the thread account's side (G8.7)."""

from uuid import UUID

from pydantic import BaseModel

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountKind


class Strict(BaseModel):
    """Arguments the model sends: a field the schema lacks is refused."""

    model_config = {"extra": "forbid"}


async def account_kind(
    transactions: Transactions, ports: PortDirectory, org: UUID
) -> AccountKind | None:
    """The account's side of the market, or None when it is not an account."""
    async with transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        facts = await ports.get(ACCOUNT_READER).account(session, org)
    return None if facts is None else facts.kind
