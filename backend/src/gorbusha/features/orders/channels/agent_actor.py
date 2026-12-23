"""Who acts in an order tool: the person, their account and its side of the market."""

from uuid import UUID

from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.orders.application.context import ActorContext
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountKind


async def side_of(
    transactions: Transactions, ports: PortDirectory, org: UUID
) -> AccountKind | None:
    """The account's side of the market, or None when it is not an account."""
    async with transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        facts = await ports.get(ACCOUNT_READER).account(session, org)
    return None if facts is None else facts.kind


async def actor_of(
    context: ToolContext, transactions: Transactions, ports: PortDirectory
) -> ActorContext | ToolErrorCode:
    """The person acting in the thread's account, or why nobody can."""
    org, user = context.scope.org_id, context.scope.user_id
    if org is None or user is None:
        return ToolErrorCode.FORBIDDEN
    kind = await side_of(transactions, ports, org)
    return ToolErrorCode.NOT_FOUND if kind is None else ActorContext(org, user, kind)
